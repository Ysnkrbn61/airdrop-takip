import sqlite3
from flask import Flask, render_template_string, request, redirect, url_for
from app import veritabani_hazirla, yeni_firsatlari_tara, DB_ADI

app = Flask(__name__)

HTML_SABLON = """
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Airdrop Takip Paneli</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 30px; }
        .container { max-width: 900px; margin: 0 auto; }
        .ust-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 15px; margin-bottom: 20px; }
        h1 { color: #38bdf8; margin: 0 0 5px 0; }
        .alt-baslik { color: #94a3b8; margin: 0; }
        .tara-btn { background: #10b981; color: #022c22; font-weight: bold; border: none; padding: 12px 18px; border-radius: 10px; cursor: pointer; font-size: 15px; }
        .tara-btn:hover { background: #34d399; }
        .tara-btn:disabled { background: #475569; color: #cbd5e1; cursor: wait; }
        .bildirim { background: #1e3a8a; color: #bfdbfe; padding: 12px 16px; border-radius: 8px; margin-bottom: 20px; border: 1px solid #3b82f6; }
        .filtreler { margin-bottom: 25px; display: flex; gap: 10px; flex-wrap: wrap; }
        .filtre-btn { background: #1e293b; color: #cbd5e1; padding: 8px 14px; border-radius: 8px; text-decoration: none; font-size: 14px; border: 1px solid #334155; }
        .filtre-btn.aktif, .filtre-btn:hover { background: #38bdf8; color: #0f172a; font-weight: bold; border-color: #38bdf8; }
        .kart { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 20px; margin-bottom: 18px; }
        .kart-ust { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
        .proje-adi { font-size: 19px; font-weight: bold; color: #f8fafc; }
        .etiketler { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
        .etiket { background: #334155; color: #38bdf8; padding: 4px 10px; border-radius: 6px; font-size: 13px; }
        .kaynak { background: #4c1d95; color: #ddd6fe; padding: 4px 10px; border-radius: 6px; font-size: 13px; }
        .tvl { background: #064e3b; color: #34d399; padding: 4px 10px; border-radius: 6px; font-size: 13px; font-weight: bold; }
        .ozet { white-space: pre-line; line-height: 1.6; color: #cbd5e1; font-size: 15px; margin-bottom: 15px; }
        .link-btn { display: inline-block; background: #2563eb; color: white; padding: 8px 14px; border-radius: 8px; text-decoration: none; font-size: 14px; }
        .link-btn:hover { background: #1d4ed8; }
        .bos { text-align: center; padding: 40px; background: #1e293b; border-radius: 12px; color: #94a3b8; }
    </style>
</head>
<body>
    <div class="container">
        <div class="ust-bar">
            <div>
                <h1>Airdrop Fırsat Özetleyici</h1>
                <p class="alt-baslik">DefiLlama & Kripto RSS + Yapay Zeka Analizleri</p>
            </div>
            <form action="/tara" method="POST" onsubmit="document.getElementById('taraBtn').disabled=true; document.getElementById('taraBtn').innerText='Taranıyor (15-20 sn)...';">
                <button id="taraBtn" type="submit" class="tara-btn">Yeni Fırsatları Tara</button>
            </form>
        </div>

        {% if mesaj %}
            <div class="bildirim">{{ mesaj }}</div>
        {% endif %}

        <div class="filtreler">
            <a href="/" class="filtre-btn {% if not secili_kategori %}aktif{% endif %}">Tümü ({{ toplam }})</a>
            {% for kat in kategoriler %}
                <a href="/?kategori={{ kat }}" class="filtre-btn {% if secili_kategori == kat %}aktif{% endif %}">{{ kat }}</a>
            {% endfor %}
        </div>

        {% if not projeler %}
            <div class="bos">Henüz kayıtlı fırsat yok. Sağ üstteki <b>Yeni Fırsatları Tara</b> butonuna basarak ilk taramayı başlatabilirsin.</div>
        {% endif %}

        {% for p in projeler %}
        <div class="kart">
            <div class="kart-ust">
                <div class="proje-adi">{{ p['ad'] }}</div>
                <div class="etiketler">
                    <span class="kaynak">{{ p['kaynak'] }}</span>
                    <span class="etiket">{{ p['kategori'] }}</span>
                    {% if p['tvl'] > 0 %}
                        <span class="tvl">TVL: ${{ "{:,.0f}".format(p['tvl']) }}</span>
                    {% endif %}
                </div>
            </div>
            <div class="ozet">{{ p['ozet'] }}</div>
            {% if p['url'] %}
                <a href="{{ p['url'] }}" target="_blank" class="link-btn">Siteye Git →</a>
            {% endif %}
        </div>
        {% endfor %}
    </div>
</body>
</html>
"""

@app.route("/")
def anasayfa():
    veritabani_hazirla()
    secili_kategori = request.args.get("kategori")
    mesaj = request.args.get("mesaj")

    baglanti = sqlite3.connect(DB_ADI)
    baglanti.row_factory = sqlite3.Row
    imlec = baglanti.cursor()

    imlec.execute("SELECT DISTINCT kategori FROM projeler ORDER BY kategori")
    kategoriler = [satir["kategori"] for satir in imlec.fetchall()]

    imlec.execute("SELECT COUNT(*) FROM projeler")
    toplam = imlec.fetchone()[0]

    if secili_kategori:
        imlec.execute("SELECT * FROM projeler WHERE kategori = ? ORDER BY id DESC", (secili_kategori,))
    else:
        imlec.execute("SELECT * FROM projeler ORDER BY id DESC")

    projeler = imlec.fetchall()
    baglanti.close()

    return render_template_string(
        HTML_SABLON,
        projeler=projeler,
        kategoriler=kategoriler,
        secili_kategori=secili_kategori,
        toplam=toplam,
        mesaj=mesaj
    )

@app.route("/tara", methods=["POST"])
def tara():
    eklenen = yeni_firsatlari_tara()
    if eklenen > 0:
        mesaj = f"Tarama tamamlandı! {eklenen} yeni fırsat analiz edilip eklendi."
    else:
        mesaj = "Tarama tamamlandı, şu an yeni bir fırsat bulunamadı (tümü zaten kayıtlı)."
    return redirect(url_for("anasayfa", mesaj=mesaj))

if __name__ == "__main__":
    veritabani_hazirla()
    app.run(debug=True)