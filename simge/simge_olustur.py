"""Newo simgesini üretir: newo.svg, newo.png (512), newo_avatar.png (Telegram, 576), newo.ico (EXE).
Sadece standart kütüphane kullanır:  python simge/simge_olustur.py"""
import struct
import zlib
from pathlib import Path

# 16x16 piksel tasarım — antenli, 4 ayaklı mini Newo
IZGARA = [
    "................",
    "................",
    "................",
    ".......YY.......",
    ".......SS.......",
    "...HBBBBBBBBB...",
    "..HBBBBBBBBBBB..",
    "BBBBEBBBBBBEBBBB",
    "BBBBEBBBBBBEBBBB",
    "..BBBBBBBBBBBB..",
    "..BBBBBMMBBBBB..",
    "...BBBBBBBBBB...",
    "...S.S....S.S...",
    "...S.S....S.S...",
    "................",
    "................",
]
RENK = {
    "B": (0x22, 0xC3, 0xA6),  # gövde (turkuaz)
    "H": (0x7F, 0xF0, 0xDA),  # parlama
    "S": (0x16, 0x8F, 0x7A),  # ayaklar / anten sapı
    "E": (0x10, 0x22, 0x33),  # gözler
    "M": (0x10, 0x22, 0x33),  # ağız
    "Y": (0xFF, 0xD2, 0x3F),  # anten ışığı
}
ARKA = (0x14, 0x1B, 0x2D)  # avatar arka planı
KLASOR = Path(__file__).resolve().parent


def piksel(boyut, arka=None, bosluk=0):
    hucre = 16 + 2 * bosluk
    olcek = boyut // hucre
    satirlar = []
    for y in range(boyut):
        satir = bytearray()
        for x in range(boyut):
            gy, gx = y // olcek - bosluk, x // olcek - bosluk
            k = IZGARA[gy][gx] if 0 <= gy < 16 and 0 <= gx < 16 else "."
            if k in RENK:
                satir += bytes(RENK[k]) + b"\xff"
            elif arka:
                satir += bytes(arka) + b"\xff"
            else:
                satir += b"\x00\x00\x00\x00"
        satirlar.append(bytes(satir))
    return satirlar


def png(boyut, arka=None, bosluk=0):
    ham = b"".join(b"\x00" + s for s in piksel(boyut, arka, bosluk))
    def parca(tur, veri):
        return struct.pack(">I", len(veri)) + tur + veri + struct.pack(">I", zlib.crc32(tur + veri) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + parca(b"IHDR", struct.pack(">IIBBBBB", boyut, boyut, 8, 6, 0, 0, 0))
            + parca(b"IDAT", zlib.compress(ham, 9)) + parca(b"IEND", b""))


def ico(boyutlar):
    resimler = [png(b) for b in boyutlar]
    bas = struct.pack("<HHH", 0, 1, len(resimler))
    konum = 6 + 16 * len(resimler)
    dizin = b""
    for b, r in zip(boyutlar, resimler):
        dizin += struct.pack("<BBBBHHII", b % 256, b % 256, 0, 0, 1, 32, len(r), konum)
        konum += len(r)
    return bas + dizin + b"".join(resimler)


def svg():
    kutular = []
    for y, satir in enumerate(IZGARA):
        for x, k in enumerate(satir):
            if k in RENK:
                kutular.append(f'<rect x="{x}" y="{y}" width="1" height="1" fill="#{"%02X%02X%02X" % RENK[k]}"/>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" width="256" height="256" '
            'shape-rendering="crispEdges"><title>Newo</title>' + "".join(kutular) + "</svg>\n")


if __name__ == "__main__":
    (KLASOR / "newo.svg").write_text(svg(), encoding="utf-8")
    (KLASOR / "newo.png").write_bytes(png(512))
    (KLASOR / "newo_avatar.png").write_bytes(png(576, ARKA, bosluk=4))
    (KLASOR / "newo.ico").write_bytes(ico([16, 32, 48, 64, 128, 256]))
    print("Simgeler oluşturuldu:", KLASOR)
