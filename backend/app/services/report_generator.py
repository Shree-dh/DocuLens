
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    KeepTogether,
)


PURPLE = colors.HexColor("#51418F")
LAVENDER = colors.HexColor("#EAE5FF")
DARK = colors.HexColor("#24233B")
MUTED = colors.HexColor("#6B7280")


def safe(value):
    if value is None:
        return "—"
    return escape(str(value))


def generate_document_pdf(document, verification):
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=17 * mm,
        leftMargin=17 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="ExtractIQ Document Verification Report",
        author="ExtractIQ",
    )

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="ReportTitle",
        parent=styles["Title"],
        textColor=PURPLE,
        fontSize=22,
        leading=27,
        alignment=TA_CENTER,
        spaceAfter=8,
    ))

    styles.add(ParagraphStyle(
        name="SectionHeading",
        parent=styles["Heading2"],
        textColor=PURPLE,
        fontSize=13,
        leading=17,
        spaceBefore=14,
        spaceAfter=8,
    ))

    styles.add(ParagraphStyle(
        name="SmallText",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
        textColor=MUTED,
    ))

    styles.add(ParagraphStyle(
        name="CellText",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
        wordWrap="CJK",
    ))

    story = []

    def heading(text):
        story.append(Paragraph(safe(text), styles["SectionHeading"]))

    def make_table(rows, widths=None):
        converted = []

        for row in rows:
            converted.append([
                Paragraph(safe(value), styles["CellText"])
                for value in row
            ])

        table = Table(
            converted,
            colWidths=widths,
            repeatRows=1,
            hAlign="LEFT",
        )

        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D8D5E5")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#F7F6FC")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))

        story.append(table)
        story.append(Spacer(1, 8))

    results = verification.get("results") or {}
    modules = results.get("modules") or {}

    document_id = document.get("id", verification.get("document_id", ""))
    filename = document.get("filename", "Document")
    document_type = document.get("document_type", "Unknown")
    overall_status = (
        verification.get("overall_status")
        or results.get("overall_status")
        or "Unknown"
    )

    # Cover / Summary
    story.append(Spacer(1, 22 * mm))
    story.append(Paragraph("EXTRACTIQ", styles["ReportTitle"]))
    story.append(Paragraph(
        "DOCUMENT VERIFICATION REPORT",
        ParagraphStyle(
            "Subtitle",
            parent=styles["Normal"],
            alignment=TA_CENTER,
            textColor=MUTED,
            fontSize=10,
            spaceAfter=18,
        )
    ))

    heading("Executive Summary")

    make_table([
        ["Report Detail", "Result"],
        ["Document", filename],
        ["Document Type", document_type],
        ["Document ID", document_id],
        ["Overall IDVE Status", overall_status],
        ["Recommendation", results.get("recommendation", "—")],
        ["Verification Engine", results.get("engine", "ExtractIQ IDVE")],
        ["Engine Version", verification.get("engine_version")
         or results.get("engine_version", "—")],
        ["Report ID", verification.get("id", "—")],
        ["Generated At", verification.get("created_at", "—")],
    ], [48 * mm, 125 * mm])

    # Document information
    heading("1. Document Information")

    make_table([
        ["Property", "Value"],
        ["Filename", filename],
        ["Document Type", document_type],
        ["Page Count", document.get("page_count", "—")],
        ["Upload Date", document.get("created_at", "—")],
        ["Review Status", document.get("status", "—")],
        ["OCR Engine", ", ".join(document.get("ocr_engines") or []) or "—"],
        ["OCR Confidence",
         f"{document.get('ocr_confidence', 0) * 100:.1f}%"
         if document.get("ocr_confidence") is not None else "—"],
        ["Average Confidence",
         f"{document.get('average_confidence', 0) * 100:.1f}%"
         if document.get("average_confidence") is not None else "—"],
    ], [48 * mm, 125 * mm])

    # OCR fields
    heading("2. OCR Extraction Results")

    fields = document.get("fields") or document.get("extracted_fields") or {}

    field_rows = [["Field", "Extracted Value", "Confidence", "Source"]]

    for field_name, field_data in fields.items():
        if isinstance(field_data, dict):
            value = field_data.get("value", "—")
            confidence = field_data.get("confidence")
            confidence_text = (
                f"{confidence * 100:.1f}%"
                if isinstance(confidence, (int, float)) else "—"
            )
            source = field_data.get("source", "—")
        else:
            value = field_data
            confidence_text = "—"
            source = "—"

        field_rows.append([
            field_name,
            value,
            confidence_text,
            source,
        ])

    if len(field_rows) == 1:
        field_rows.append(["No fields extracted", "—", "—", "—"])

    make_table(
        field_rows,
        [35 * mm, 65 * mm, 30 * mm, 43 * mm],
    )

    raw_text = document.get("raw_text")

    if raw_text:
        heading("Extracted OCR Text")
        story.append(Paragraph(
            safe(raw_text).replace("\n", "<br/>"),
            styles["SmallText"],
        ))
        story.append(Spacer(1, 8))

    # IDVE modules
    heading("3. IDVE Verification Results")

    module_rows = [["Verification Module", "Status", "Checks"]]

    for key, module in modules.items():
        checks = list(module.get("checks") or [])

        for page in module.get("pages") or []:
            checks.extend(page.get("checks") or [])

        module_rows.append([
            key.replace("_", " ").title(),
            module.get("overall_status", "Unknown"),
            len(checks),
        ])

    make_table(module_rows, [75 * mm, 55 * mm, 43 * mm])

    # Individual verification checks
    heading("4. Individual Verification Checks")

    for module_key, module in modules.items():
        module_title = module_key.replace("_", " ").title()

        story.append(Paragraph(
            safe(module_title),
            styles["Heading3"],
        ))

        checks = []

        for check in module.get("checks") or []:
            checks.append((check, None))

        for page in module.get("pages") or []:
            for check in page.get("checks") or []:
                checks.append((check, page.get("page")))

        check_rows = [["Check", "Status", "Message"]]

        for check, page_number in checks:
            name = check.get("name") or check.get("field") or "Check"
            if page_number:
                name += f" (Page {page_number})"

            check_rows.append([
                name.replace("_", " ").title(),
                check.get("status", "Unknown"),
                check.get("message", "—"),
            ])

        if len(check_rows) == 1:
            check_rows.append([
                "No individual checks",
                "—",
                "No checks recorded for this module.",
            ])

        make_table(
            check_rows,
            [43 * mm, 32 * mm, 98 * mm],
        )

        missing = module.get("missing_fields") or []
        if missing:
            story.append(Paragraph(
                "Missing fields: " + safe(", ".join(missing)),
                styles["SmallText"],
            ))

        warnings = module.get("warnings") or []
        for warning in warnings:
            story.append(Paragraph(
                "Warning: " + safe(warning),
                styles["SmallText"],
            ))

        story.append(Spacer(1, 5))

    # Reviewer information
    heading("5. Reviewer Information")

    make_table([
        ["Property", "Value"],
        ["Review Status", document.get("status", "—")],
        ["Reviewer Notes", document.get("reviewer_notes", "—")],
    ], [48 * mm, 125 * mm])

    # Technical information
    heading("6. Technical Information")

    make_table([
        ["Property", "Value"],
        ["Verification Engine", results.get("engine", "ExtractIQ IDVE")],
        ["Engine Version", results.get("engine_version", "—")],
        ["Verification Report ID", verification.get("id", "—")],
        ["Document ID", document_id],
    ], [48 * mm, 125 * mm])

    story.append(Spacer(1, 15))
    story.append(Paragraph(
        "Generated by ExtractIQ. This report presents automated "
        "document processing and verification results. Automated "
        "verification does not replace authorized human review.",
        styles["SmallText"],
    ))

    def add_page_number(canvas, document_template):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(
            17 * mm,
            10 * mm,
            "ExtractIQ | Confidential Document Report",
        )
        canvas.drawRightString(
            A4[0] - 17 * mm,
            10 * mm,
            f"Page {document_template.page}",
        )
        canvas.restoreState()

    doc.build(
        story,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number,
    )

    buffer.seek(0)
    return buffer
