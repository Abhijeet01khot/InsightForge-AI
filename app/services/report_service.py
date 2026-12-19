from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor


def render_report(filename, run_id, analysis):
    output = BytesIO()
    styles = getSampleStyleSheet()
    story = []

    def paragraph(text, style="BodyText"):
        story.append(Paragraph(escape(str(text)), styles[style]))

    paragraph("InsightForge AI", "Title")
    paragraph("Business analysis report", "Heading1")
    paragraph(f"{filename} | Analysis run {run_id}")
    if analysis.get("validation_status") == "verified" and analysis.get("ai_interpretation"):
        paragraph("Executive summary", "Heading2")
        for statement in analysis["ai_interpretation"].split("\n\n"):
            paragraph(statement)
    paragraph("Dataset overview", "Heading2")
    paragraph(f"{analysis.get('row_count', 0):,} rows and {analysis.get('column_count', 0):,} columns. "
              f"{analysis.get('duplicate_row_count', 0):,} duplicate rows. "
              f"{analysis.get('missing_columns_count', 0):,} columns contain missing values.")
    paragraph("Findings and suggested actions", "Heading2")
    for finding in analysis.get("insights", []):
        paragraph(finding["title"], "Heading3")
        paragraph(finding["description"])
        share = finding.get("evidence", {}).get("share_of_recorded_revenue_pct")
        if share is not None and 0 <= share <= 100:
            chart = Drawing(300, 18)
            chart.add(Rect(0, 3, 300, 12, fillColor=HexColor("#e2e8f0"), strokeColor=None))
            chart.add(Rect(0, 3, 3 * share, 12, fillColor=HexColor("#2563eb"), strokeColor=None))
            story.append(chart)
        if finding.get("recommendation"):
            paragraph("Suggested action: " + finding["recommendation"])
    if not analysis.get("insights"):
        paragraph("The configured checks returned no findings.")
    story.append(Spacer(1, 12))
    paragraph("Methodology and limitations", "Heading2")
    paragraph("Results reflect the uploaded records. Missing records and incomplete periods can affect totals. "
              "Associations do not establish causation. Forecasts depend on continued historical patterns.")
    if analysis.get("insights_truncated"):
        paragraph("Only the first 20 findings were retained in this run.")
    SimpleDocTemplate(output, pagesize=A4, title="InsightForge business analysis").build(story)
    return output.getvalue()
