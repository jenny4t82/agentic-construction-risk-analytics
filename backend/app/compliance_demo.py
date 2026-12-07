
from datetime import datetime, timezone

from backend.app.compliance import POLICY_CATALOG, check_compliance


def ask_choice(prompt, choices):
    while True:
        answer = input(prompt).strip().lower()
        if answer in choices:
            return answer
        print("Please enter one of: " + ", ".join(choices))


def check_one_event():
    event_id = input("Event ID: ").strip()
    while not event_id:
        print("Event ID cannot be empty.")
        event_id = input("Event ID: ").strip()

    work_area = input("Work area / zone: ").strip()
    while not work_area:
        print("Work area / zone cannot be empty.")
        work_area = input("Work area / zone: ").strip()

    policy_choice = ask_choice(
        "Select policy to check:\n"
        "1. C001 - Helmet Requirement\n"
        "2. C002 - PPE Kit Requirement\n"
        "3. C003 - Safety Vest Requirement\n"
        "4. C004 - Face Mask Requirement\n"
        "Choice (1/2/3/4): ",
        {"1", "2", "3", "4"},
    )
    rule_id = {"1": "C001", "2": "C002", "3": "C003", "4": "C004"}[policy_choice]
    rule = next(rule for rule in POLICY_CATALOG if rule.rule_id == rule_id)

    event = {
        "observation_id": event_id,
        "observed_at": datetime.now(timezone.utc),
        "work_area": work_area,
        "findings": [],
    }
    policy_context = None
    if rule.related_hazard_type is not None:
        evidence_prompts = {
            "C001": ("Helmet evidence", "missing helmet", "positive helmet inspection"),
            "C003": ("Safety vest evidence", "missing vest", "positive vest inspection"),
            "C004": ("Face mask evidence", "missing mask", "positive face mask inspection"),
        }
        label, missing_choice, positive_choice = evidence_prompts[rule.rule_id]
        finding_choice = ask_choice(
            f"{label} ({missing_choice} / {positive_choice} / insufficient evidence): ",
            {missing_choice, positive_choice, "insufficient evidence"},
        )
        if finding_choice == missing_choice:
            event["findings"].append({
                "detected_hazard_id": 1,
                "hazard_type": rule.related_hazard_type,
                "source_label": rule.explicit_model_label,
            })
        elif finding_choice == positive_choice:
            event["manual_inspection"] = {
                "authorized": True,
                rule.positive_inspection_field: True,
                "inspection_reference": f"synthetic-{rule.rule_id.lower()}-terminal-demo",
            }

    if rule.related_hazard_type is not None:
        applies = ask_choice(
            f"{rule.rule_id} applies in this work area? (Yes / No / Unknown): ",
            {"yes", "no", "unknown"},
        )
        if applies == "yes":
            policy_context = {"rules_by_work_area": {work_area: [rule.rule_id]}}
        elif applies == "no":
            policy_context = {"rules_by_work_area": {work_area: []}}

    result = check_compliance(
        event, policies=[rule], site_context=policy_context,
    )["results"][0]

    print("\nEvent ID:", event_id)
    print("Work Area:", work_area)
    print(f"Policy: {rule.rule_id} - {rule.name}")
    if rule.rule_id == "C002":
        print("Policy context: unknown; PPE kit components are undefined")
    print("Result:", result["result"])
    print("Reason:", result["reason"])


def main():
    print("COMPLIANCE AGENT\n")
    print("Entered events and policy applicability are test inputs, not verified site inspection records.\n")

    while True:
        check_one_event()
        again = ask_choice("Check another event? (y/n): ", {"y", "n"})
        if again == "n":
            break
        print()


if __name__ == "__main__":
    main()
