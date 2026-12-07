import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const css=readFileSync(new URL('../src/styles/ledger.css',import.meta.url),'utf8');
const shell=readFileSync(new URL('../src/styles/ledgerShell.css',import.meta.url),'utf8');
const global=readFileSync(new URL('../src/index.css',import.meta.url),'utf8');
function contrast(a,b){const lum=h=>{const c=[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4);return c[0]*.2126+c[1]*.7152+c[2]*.0722;};return(Math.max(lum(a),lum(b))+.05)/(Math.min(lum(a),lum(b))+.05);}
test('Quiet Jade tokens are centralized and inherited by shell and pages',()=>{for(const token of ['--ss-forest-dark: #27392E','--ss-forest-deep: #1B2C23','--ss-jade: #3C6852','--ss-jade-hover: #315741','--ss-sage-highlight: #DEE8E0','--ss-pale-sage: #EDF3ED','--ss-page: #F3F6F0','--ss-surface: #FFFFFF','--ss-ivory: #FFFFFD','--ss-ink: #1F2C25','--ss-muted: #5F7066','--ss-border: #D3DDD4','--ss-soft-teal: #79AAAA'])assert.ok(global.includes(token));for(const token of ['--ledger-side:var(--ss-forest-dark)','--ledger-accent:var(--ss-jade)','--ledger-selected:var(--ss-sage-highlight)','--ledger-bg:var(--ss-page)','--ledger-ai:#2B59E8'])assert.ok(css.includes(token));assert.match(shell,/aria-current=page.*var\(--ledger-selected\)/);});
test('Quiet Jade normal-text combinations meet WCAG AA',()=>{for(const [fg,bg]of [['#1F2C25','#FFFFFF'],['#5F7066','#FFFFFF'],['#5F7066','#F3F6F0'],['#FFFFFF','#3C6852'],['#1B2C23','#DEE8E0'],['#BDCEC0','#27392E'],['#3C6852','#EDF3ED']])assert.ok(contrast(fg,bg)>=4.5,fg+' on '+bg);});
test('Quiet Jade focus indicators contrast against their adjacent surface',()=>{for(const [fg,bg]of [['#3C6852','#FFFFFF'],['#3C6852','#F3F6F0'],['#DEE8E0','#27392E']])assert.ok(contrast(fg,bg)>=3);assert.match(shell,/ledger-sidebar :focus-visible/);});
test('Quiet Jade frequency override is scoped and retains readable selection',()=>{assert.match(css,/ledger-frequency-chart \.ledger-track/);assert.match(css,/\[data-selected=true\].*var\(--ledger-selected\)/);assert.doesNotMatch(shell,/#2B59E8/);});
