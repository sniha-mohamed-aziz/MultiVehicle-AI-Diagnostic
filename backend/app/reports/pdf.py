"""French-language professional diagnostic report (ReportLab)."""
import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.reports.qr import qr_png
from app.schemas.ai import COMPONENTS, SENSOR_PARAMS
from app.schemas.diagnostic import DiagnosticOut

NAVY = colors.HexColor("#0b1220")
BLUE = colors.HexColor("#1f6fe5")
GREY = colors.HexColor("#5b6472")
LIGHT = colors.HexColor("#eef2f8")
SEV_COLOR = {"none": colors.HexColor("#1d9b5e"), "info": BLUE, "warning": colors.HexColor("#d9822b"), "critical": colors.HexColor("#d6293e")}
SEV_FR = {"none": "Aucune anomalie signalée", "info": "Information", "warning": "Avertissement", "critical": "Critique"}
SOURCE_FR = {"simulated": "Valeurs SIMULÉES (non mesurées sur véhicule réel)", "dataset": "Échantillon de jeu de données", "real": "Non disponible (version simulation uniquement)",
             "wokwi": "Valeurs SIMULÉES par l'ECU virtuel Wokwi (ESP32 simulé)", "obd_emulator": "Valeurs SIMULÉES par un émulateur ELM327 (pas un véhicule)"}
STATUS_FR = {"ok": "Aucune anomalie signalée", "warning": "Avertissement", "critical": "Critique", "not_evaluated": "Non évalué"}


def _s(text: object) -> str:
    """ReportLab's built-in fonts are Latin-1 only; replace anything else rather than crash."""
    t = str(text)
    for a, b in (("≥", ">="), ("≤", "<="), ("—", "-"), ("–", "-"), ("’", "'"), ("“", '"'), ("”", '"'), ("→", "->")):
        t = t.replace(a, b)
    return t.encode("latin-1", "replace").decode("latin-1").replace("<", "&lt;").replace(">", "&gt;").replace("&amp;", "&")


def _styles():
    base = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle("h1", parent=base["Title"], fontName="Helvetica-Bold", fontSize=18, textColor=NAVY, alignment=TA_LEFT, spaceAfter=2),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11, textColor=BLUE, spaceBefore=10, spaceAfter=4),
        "p": ParagraphStyle("p", parent=base["BodyText"], fontName="Helvetica", fontSize=9, leading=12, textColor=colors.HexColor("#1b2230")),
        "small": ParagraphStyle("small", parent=base["BodyText"], fontName="Helvetica", fontSize=7.5, leading=10, textColor=GREY),
        "cell": ParagraphStyle("cell", parent=base["BodyText"], fontName="Helvetica", fontSize=8.5, leading=11),
        "cellb": ParagraphStyle("cellb", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=8.5, leading=11),
        "banner": ParagraphStyle("banner", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=colors.HexColor("#7a4a00")),
    }


def _kv_table(rows: list[tuple[str, str]], st, width: float) -> Table:
    data = [[Paragraph(_s(k), st["cellb"]), Paragraph(_s(v), st["cell"])] for k, v in rows]
    t = Table(data, colWidths=[width * 0.42, width * 0.58])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cfd6e2")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def _grid(header: list[str], rows: list[list[str]], widths: list[float], st) -> Table:
    data = [[Paragraph(f"<b>{_s(h)}</b>", st["cell"]) for h in header]] + [[Paragraph(_s(c), st["cell"]) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cfd6e2")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def _fmt(n: float, unit: str) -> str:
    if unit in ("kPa", "rpm") and abs(n) >= 100:
        return f"{n:.0f}"
    return f"{n:.2f}".rstrip("0").rstrip(".") if unit == "V" else f"{n:.1f}"


def build_report_pdf(diag: DiagnosticOut, reference: str, verification_code: str, verification_url: str, app_name: str, issued_at: datetime, issued_by: str | None = None) -> bytes:
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=26 * mm, bottomMargin=20 * mm,
                            title=f"Rapport de diagnostic {reference}", author=app_name)
    width = A4[0] - 32 * mm
    v, spec, cust = diag.vehicle, diag.vehicle.spec, diag.vehicle.customer
    ai = diag.ai_result
    code_fmt = "-".join(verification_code[i:i + 4] for i in range(0, 16, 4))
    story: list = []

    story.append(Paragraph("Rapport de diagnostic moteur", st["h1"]))
    story.append(Paragraph(_s(f"Référence {reference}  ·  Émis le {issued_at.strftime('%d/%m/%Y à %H:%M')} UTC"
                              + (f"  ·  Émis par : {issued_by}" if issued_by else "")), st["small"]))
    story.append(Spacer(1, 4 * mm))

    banner = Table([[Paragraph(
        ("ANALYSE PAR MODÈLE ENTRAÎNÉ EN SIMULATION — Le modèle a été entraîné uniquement sur des données simulées et n'a jamais été validé sur un véhicule réel ; ses scores ne sont pas des probabilités calibrées. "
         if ai.mode == "MODEL" else
         "ANALYSE DÉMO — Les résultats proviennent d'un fournisseur à base de règles heuristiques, sans modèle d'IA entraîné. ")
        + ("Les valeurs de capteurs sont SIMULÉES. " if diag.data_source in ("simulated", "wokwi", "obd_emulator") else "")
        + "Ce document ne constitue pas un diagnostic certifié.", st["banner"])]], colWidths=[width])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff4de")), ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#e0a040")),
                                ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story += [banner, Spacer(1, 3 * mm)]

    half = (width - 6 * mm) / 2
    owner = _kv_table([("Nom complet", cust.full_name), ("CIN (masqué)", cust.cin_masked)], st, half)
    vehicle = _kv_table([("Marque / modèle", f"{spec.brand} {spec.model}"), ("Année", str(v.manufacturing_year)),
                         ("Matricule", v.matricule), ("Carte grise n°", v.registration_card_number), ("VIN", v.vin or "Non renseigné")], st, half)
    story.append(Paragraph("Propriétaire et identification du véhicule", st["h2"]))
    side = Table([[owner, vehicle]], colWidths=[half + 3 * mm, half + 3 * mm])
    side.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 3 * mm)]))
    story.append(side)

    story.append(Paragraph("Caractéristiques techniques", st["h2"]))
    story.append(_kv_table([
        ("Carburant", spec.fuel_type), ("Type de moteur", spec.engine_type),
        ("Cylindrée", f"{spec.displacement_l:.1f} L ({spec.displacement_cc} cm³)"), ("Cylindres", str(spec.cylinders)),
        ("Source des données", SOURCE_FR.get(diag.data_source, diag.data_source)),
        ("Date du diagnostic", diag.created_at.strftime("%d/%m/%Y %H:%M")), ("Échantillons analysés", str(diag.sample_count))], st, width))

    story.append(Paragraph("Relevés des capteurs", st["h2"]))
    rows = []
    for key, stat in diag.sensor_summary.items():
        meta = SENSOR_PARAMS[key]
        rows.append([meta["fr"], stat.unit, _fmt(stat.mean, stat.unit), _fmt(stat.min, stat.unit), _fmt(stat.max, stat.unit)])
    story.append(_grid(["Paramètre", "Unité", "Moyenne", "Min.", "Max."], rows, [width * .46, width * .12, width * .14, width * .14, width * .14], st))

    story.append(Paragraph("Codes défaut (DTC)", st["h2"]))
    if diag.dtc_codes:
        story.append(_grid(["Code", "Description"], [[d.code, d.description.fr if d.description else "Code non reconnu (hors dictionnaire générique)"] for d in diag.dtc_codes],
                           [width * .16, width * .84], st))
    else:
        story.append(Paragraph("Aucun code défaut fourni.", st["p"]))

    sev = ai.overall_severity
    head = Table([[Paragraph(f"<b>Gravité globale : {_s(SEV_FR[sev])}</b>", ParagraphStyle("sv", parent=st["p"], textColor=colors.white)),
                   Paragraph(("<b>Confiance : non calibrée (modèle entraîné en simulation, scores indicatifs)</b>" if ai.mode == "MODEL" else "<b>Confiance du modèle : non disponible (aucun modèle entraîné)</b>"), ParagraphStyle("cf", parent=st["p"], textColor=colors.white))]],
                 colWidths=[width * .45, width * .55])
    head.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), SEV_COLOR[sev]), ("BACKGROUND", (1, 0), (1, 0), GREY),
                              ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    story += [KeepTogether([Paragraph("Résultats du diagnostic", st["h2"]), head, Spacer(1, 2 * mm), Paragraph(_s(ai.summary.fr), st["p"]), Spacer(1, 2 * mm)])]

    for f in ai.faults:
        block: list = [Paragraph(f"<b>{_s(f.title.fr)}</b> — <font color='{SEV_COLOR[f.severity].hexval().replace('0x', '#')}'>{_s(SEV_FR[f.severity])}</font>", st["p"])]
        if f.component_ids:
            block.append(Paragraph(_s("Éléments concernés : " + ", ".join(COMPONENTS[c].fr for c in f.component_ids)), st["small"]))
        if f.related_dtc:
            block.append(Paragraph(_s("DTC associés : " + ", ".join(f.related_dtc)), st["small"]))
        if f.evidence:
            block.append(_grid(["Mesure", "Valeur", "Seuil / remarque"], [[
                SENSOR_PARAMS.get(e.parameter, {}).get("fr", "Code défaut" if e.parameter == "dtc" else e.parameter),
                f"{_fmt(e.observed, e.unit)} {e.unit}" if e.observed is not None else "—",
                (e.threshold.fr + " - " if e.threshold else "") + e.note.fr] for e in f.evidence], [width * .26, width * .14, width * .60], st))
        if f.possible_causes:
            block.append(Paragraph("<b>Causes possibles</b>", st["small"]))
            block += [Paragraph("• " + _s(c.fr), st["p"]) for c in f.possible_causes]
        if f.recommendations:
            block.append(Paragraph("<b>Recommandations</b>", st["small"]))
            block += [Paragraph("• " + _s(r.fr), st["p"]) for r in f.recommendations]
        block.append(Spacer(1, 3 * mm))
        story.append(KeepTogether(block))
    if not ai.faults:
        story.append(Paragraph("Aucune anomalie signalée.", st["p"]))

    story.append(Paragraph("État des composants (modèle ML + règles)" if ai.mode == "MODEL" else "État des composants (règles DÉMO)", st["h2"]))
    story.append(_grid(["Composant", "Statut"], [[c.label.fr, STATUS_FR[c.status]] for c in ai.components], [width * .5, width * .5], st))

    story.append(Paragraph("Conclusion", st["h2"]))
    story.append(Paragraph(_s(ai.summary.fr + " Toute intervention doit être confirmée par un contrôle physique par un technicien qualifié."), st["p"]))
    story.append(Spacer(1, 1.5 * mm))
    story.append(Paragraph("<b>Limites</b>", st["small"]))
    story += [Paragraph("• " + _s(lim.fr), st["small"]) for lim in ai.limitations]

    qr = Image(io.BytesIO(qr_png(verification_url)), width=30 * mm, height=30 * mm)
    qr_tbl = Table([[qr, [Paragraph("<b>Vérification du rapport</b>", st["p"]),
                          Paragraph("Scannez le QR code pour consulter la page de vérification publique. Elle ne contient aucune donnée personnelle (ni nom, ni CIN, ni matricule).", st["small"]),
                          Spacer(1, 1.5 * mm), Paragraph(_s(f"Code : {code_fmt}"), st["cellb"]), Paragraph(_s(verification_url), st["small"])]]],
                   colWidths=[34 * mm, width - 34 * mm])
    qr_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cfd6e2")), ("BACKGROUND", (0, 0), (-1, -1), LIGHT)]))
    story += [Spacer(1, 5 * mm), KeepTogether([qr_tbl])]

    def _frame(canvas, d):
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(NAVY)
        canvas.rect(0, h - 20 * mm, w, 20 * mm, stroke=0, fill=1)
        canvas.setFillColor(BLUE)
        canvas.circle(22 * mm, h - 10 * mm, 4.2 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawCentredString(22 * mm, h - 11.4 * mm, "AD")
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(30 * mm, h - 11.5 * mm, _s(app_name))
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(w - 16 * mm, h - 11.5 * mm, _s(reference))
        canvas.setFillColor(GREY)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(16 * mm, 10 * mm, _s(f"{app_name} — rapport généré automatiquement — " + ("analyse ML (simulation)" if ai.mode == "MODEL" else "analyse DÉMO")))
        canvas.drawRightString(w - 16 * mm, 10 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_frame, onLaterPages=_frame)
    return buf.getvalue()
