import { useId, useRef, type KeyboardEvent, type ReactNode } from 'react';

export interface PageTabItem { id: string; label: string; content: ReactNode }
export function PageTabs({ tabs, selectedId, onSelectedIdChange }: {
  tabs: PageTabItem[]; selectedId: string; onSelectedIdChange: (id: string) => void;
}) {
  const instanceId = useId();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const safeSelectedId = tabs.some(tab => tab.id === selectedId) ? selectedId : tabs[0]?.id;
  const tabId = (id: string) => `${instanceId}-tab-${id}`;
  const panelId = (id: string) => `${instanceId}-panel-${id}`;
  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    let target: number | null = null;
    if (event.key === 'ArrowRight') target = (index + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') target = (index + tabs.length - 1) % tabs.length;
    else if (event.key === 'Home') target = 0;
    else if (event.key === 'End') target = tabs.length - 1;
    if (target !== null) {
      event.preventDefault();
      const tab = tabs[target];
      if (tab) { onSelectedIdChange(tab.id); tabRefs.current[target]?.focus(); }
    }
  };
  return <div className="page-tabs">
    <div className="page-tabs-list" role="tablist" aria-label="Page sections">
      {tabs.map((tab, index) => <button key={tab.id} ref={element => { tabRefs.current[index] = element; }}
        id={tabId(tab.id)} type="button" role="tab" aria-selected={safeSelectedId === tab.id}
        aria-controls={panelId(tab.id)} tabIndex={safeSelectedId === tab.id ? 0 : -1}
        className={`page-tabs-tab${safeSelectedId === tab.id ? ' is-active' : ''}`}
        onClick={() => onSelectedIdChange(tab.id)} onKeyDown={event => onKeyDown(event, index)}>{tab.label}</button>)}
    </div>
    {tabs.map(tab => <section key={tab.id} id={panelId(tab.id)} role="tabpanel" aria-labelledby={tabId(tab.id)}
      tabIndex={0} hidden={safeSelectedId !== tab.id} className="page-tabs-panel">{tab.content}</section>)}
  </div>;
}
