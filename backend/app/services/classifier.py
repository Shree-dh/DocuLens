RULES = [
    ("Form 16", ["form 16", "certificate under section 203", "tds certificate", "form no. 16"]),
    ("ITR", ["income tax return", "itr-v", "acknowledgement number", "return of income"]),
    ("Bank Statement", ["bank statement", "account statement", "statement of account", "opening balance", "closing balance", "transaction date"]),
    ("Salary Slip", ["salary slip", "payslip", "pay slip", "net pay", "earnings and deductions"]),
    ("Electricity Bill", ["electricity bill", "consumer number", "units consumed", "bill date", "due date"]),
("PAN Card", [
    "pan card",
    "income tax department",
    "incometaxdepartment",
    "permanent account number",
    "permanentaccountnumber",
    "permanent account",
]),
    ("Aadhaar Card", ["unique identification authority", "government of india", "aadhaar", "आधार"]),
]

def classify(text: str, filename: str = "") -> tuple[str, float]:
    hay = f"{text}\n{filename}".lower()
    scores = [(label, sum(1 for token in tokens if token in hay)) for label, tokens in RULES]
    label, score = max(scores, key=lambda x: x[1])
    if score == 0: return "General Document", 0.35
    return label, min(0.96, 0.58 + score * 0.11)
