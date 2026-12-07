"""Word raporu oluşturma ve Gmail ile gönderme."""
from __future__ import annotations

import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

from ortak import AYLAR, GUN_ADLARI, RAPORLAR, gizli, tr_sayi, tr_tarih

VURGU = RGBColor(0x1F, 0x4E, 0x79)
GRI = RGBColor(0x59, 0x59, 0x59)


def donem_adi(saat: int) -> str:
    return "Sabah" if saat < 11 else ("Öğle" if saat < 17 else "Akşam")


def _link_ekle(paragraf, metin: str, url: str, kalin: bool = False, boyut: int = 12):
    rid = paragraf.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hl = OxmlElement("w:hyperlink")
    hl.set(qn("r:id"), rid)
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    renk = OxmlElement("w:color"); renk.set(qn("w:val"), "1F4E79"); rpr.append(renk)
    if kalin:
        rpr.append(OxmlElement("w:b"))
    sz = OxmlElement("w:sz"); sz.set(qn("w:val"), str(boyut * 2)); rpr.append(sz)
    r.append(rpr)
    t = OxmlElement("w:t"); t.text = metin; t.set(qn("xml:space"), "preserve")
    r.append(t)
    hl.append(r)
    paragraf._p.append(hl)


def _ayir(doc):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    pPr = p._p.get_or_add_pPr()
    alt = OxmlElement("w:pBdr")
    cizgi = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "4"), ("w:space", "1"), ("w:color", "D9D9D9")):
        cizgi.set(qn(k), v)
    alt.append(cizgi)
    pPr.append(alt)


def word_olustur(an: datetime, baslangic: datetime | None, haberler: list[dict],
                 steam_uyarilari: list[dict], haftalik: tuple[list[dict], int] | None,
                 aylik: dict | None = None, donem: str | None = None) -> Path:
    doc = Document()
    for bolum in doc.sections:
        bolum.left_margin = bolum.right_margin = Cm(2.2)
        bolum.top_margin = bolum.bottom_margin = Cm(2)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    donem = donem or donem_adi(an.hour)
    baslik = doc.add_heading(f"Oyun Haberleri — {donem} Raporu", level=0)
    for r in baslik.runs:
        r.font.color.rgb = VURGU
    alt = doc.add_paragraph()
    aralik = (f"Kapsanan dönem: {tr_tarih(baslangic)} – {tr_tarih(an)}" if baslangic
              else "İlk rapor: ajan başladığından beri gelen haberler")
    r = alt.add_run(f"{GUN_ADLARI[an.weekday()]}, {tr_tarih(an)}  ·  {aralik}")
    r.font.color.rgb = GRI
    r.font.size = Pt(10)

    kaynaklar = sorted({h["kaynak"] for h in haberler})
    ozet = doc.add_paragraph()
    ozet.add_run(f"{len(haberler)} haber").bold = True
    ozet.add_run(f", {len(kaynaklar)} kaynak")
    if steam_uyarilari:
        ozet.add_run("  ·  ")
        ozet.add_run(f"{len(steam_uyarilari)} Steam hareketi").bold = True

    # ---- Haftalık Steam özeti (Pazar)
    if haftalik is not None:
        oyunlar, olcum = haftalik
        doc.add_heading("Haftanın En Çok Oynanan Oyunları (Steam)", level=1)
        if oyunlar:
            tablo = doc.add_table(rows=1, cols=4)
            tablo.style = "Light Grid Accent 1"
            for i, b in enumerate(["#", "Oyun", "Ortalama eşzamanlı oyuncu", "Haftalık zirve"]):
                tablo.rows[0].cells[i].text = b
            for sira, o in enumerate(oyunlar, 1):
                hucre = tablo.add_row().cells
                hucre[0].text = str(sira)
                hucre[1].text = o["ad"]
                hucre[2].text = tr_sayi(o["ortalama"])
                hucre[3].text = tr_sayi(o["zirve"])
            not_ = doc.add_paragraph()
            nr = not_.add_run(f"Son 7 gündeki {olcum} saatlik SteamCharts ölçümüne göre. "
                              "Sıralama haftalık ortalama eşzamanlı oyuncu sayısına göredir.")
            nr.font.size = Pt(9); nr.font.color.rgb = GRI
            if olcum < 140:
                nr2 = not_.add_run(" (Ajan henüz tam bir hafta çalışmadığı için veri eksik.)")
                nr2.font.size = Pt(9); nr2.font.color.rgb = GRI
        else:
            doc.add_paragraph("Henüz yeterli SteamCharts verisi yok.")

    # ---- Aylık Türk yayıncı sıralaması
    if aylik is not None:
        doc.add_heading(f"{AYLAR[an.month - 1]} Ayının En Çok İzlenen Türk Yayıncıları", level=1)
        if aylik.get("hata"):
            doc.add_paragraph(f"Streams Charts verisi alınamadı: {aylik['hata']}")
        else:
            tablo = doc.add_table(rows=1, cols=5)
            tablo.style = "Light Grid Accent 1"
            for i, b in enumerate(["#", "Yayıncı", "İzlenme saati", "Ort. izleyici", "Zirve izleyici"]):
                tablo.rows[0].cells[i].text = b
            for k in aylik["kanallar"]:
                h = tablo.add_row().cells
                h[0].text = str(k["sira"]); h[1].text = k["ad"]
                h[2].text = tr_sayi(k.get("izlenme_saati"))
                h[3].text = tr_sayi(k.get("ort_izleyici"))
                h[4].text = tr_sayi(k.get("zirve"))
            n = doc.add_paragraph()
            nr = n.add_run(f"Kaynak: Streams Charts, Türkçe yayınlar, {aylik['donem']}, izlenme saatine göre.")
            nr.font.size = Pt(9); nr.font.color.rgb = GRI
            if aylik.get("tweet"):
                tp = doc.add_paragraph()
                et = tp.add_run("X taslağı: "); et.bold = True; et.font.size = Pt(10); et.font.color.rgb = VURGU
                tr = tp.add_run(aylik["tweet"]); tr.italic = True; tr.font.size = Pt(10); tr.font.color.rgb = GRI

    # ---- Steam hareketleri
    if steam_uyarilari:
        doc.add_heading("Steam'de Öne Çıkan Hareketler", level=1)
        for u in steam_uyarilari:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(u["mesaj"])
            z = p.add_run(f"  ({u['zaman'][11:16]})")
            z.font.color.rgb = GRI; z.font.size = Pt(9)

    # ---- Haberler (kaynağa göre değil, zamana göre; en yeni üstte)
    doc.add_heading("Haberler", level=1)
    if not haberler:
        doc.add_paragraph("Bu dönemde yeni haber bulunmadı.")
    for h in haberler:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        _link_ekle(p, h["baslik"], h["url"], kalin=True, boyut=12)

        bilgi = doc.add_paragraph()
        bilgi.paragraph_format.space_after = Pt(4)
        metin = f"{h['kaynak']} · {h['bulunma'][11:16]}"
        if h.get("diger_kaynaklar"):
            metin += " · Ayrıca: " + ", ".join(h["diger_kaynaklar"])
        br = bilgi.add_run(metin)
        br.font.size = Pt(9); br.font.color.rgb = GRI

        if h.get("ozet"):
            doc.add_paragraph(h["ozet"]).paragraph_format.space_after = Pt(4)
        if h.get("tweet"):
            tp = doc.add_paragraph()
            tp.paragraph_format.left_indent = Cm(0.6)
            etiket = tp.add_run("X taslağı: ")
            etiket.bold = True; etiket.font.size = Pt(10); etiket.font.color.rgb = VURGU
            tr = tp.add_run(h["tweet"])
            tr.italic = True; tr.font.size = Pt(10); tr.font.color.rgb = GRI
        _ayir(doc)

    son = doc.add_paragraph()
    son.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sr = son.add_run("Bu rapor Newo tarafından otomatik hazırlanmıştır. "
                     "Özetler yapay zekâ ile üretilmiştir; paylaşmadan önce kaynağı kontrol edin.")
    sr.font.size = Pt(8); sr.font.color.rgb = GRI

    dosya = RAPORLAR / f"Oyun_Haberleri_{an:%Y-%m-%d_%H%M}.docx"
    doc.save(dosya)
    return dosya


def eposta_gonder(dosya: Path, konu: str, govde: str) -> None:
    gonderen = gizli("GMAIL_ADRESI")
    sifre = gizli("GMAIL_UYGULAMA_SIFRESI").replace(" ", "")
    alici = gizli("RAPOR_ALICI") or gonderen
    if not gonderen or not sifre:
        raise RuntimeError(".env dosyasında GMAIL_ADRESI veya GMAIL_UYGULAMA_SIFRESI boş")

    mesaj = EmailMessage()
    mesaj["From"] = f"Newo <{gonderen}>"
    mesaj["To"] = alici
    mesaj["Subject"] = konu
    mesaj.set_content(govde)
    mesaj.add_attachment(dosya.read_bytes(), maintype="application",
                         subtype="vnd.openxmlformats-officedocument.wordprocessingml.document",
                         filename=dosya.name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(gonderen, sifre)
        smtp.send_message(mesaj)
