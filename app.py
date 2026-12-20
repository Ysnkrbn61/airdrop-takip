import sqlite3
import requests
import feedparser
from concurrent.futures import ThreadPoolExecutor
from google import genai

client = genai.Client()
DB_ADI = "airdroplar.db"

HARIC_KATEGORILER = {"CEX", "Bridge", "Chain", "RWA", "Stablecoin Issuer", "Payment"}
HARIC_KELIMELER = ("binance", "coinbase", "wbtc", "wrapped", "tether", "circle", "blackrock", "staked eth")

RSS_KAYNAKLARI = [
    "https://cointelegraph.com/rss",
    "https://decrypt.co/feed",
]
AIRDROP_KELIMELERI = ("airdrop", "testnet", "points", "claim", "rewards", "token launch", "tge")


def veritabani_hazirla():
    baglanti = sqlite3.connect(DB_ADI)
    imlec = baglanti.cursor()
    imlec.execute("""
        CREATE TABLE IF NOT EXISTS projeler (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ad TEXT UNIQUE,
            kategori TEXT,
            kaynak TEXT,
            tvl REAL,
            url TEXT,
            ozet TEXT,
            eklenme_tarihi TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    baglanti.commit()
    baglanti.close()


def proje_kayitli_mi(proje_adi):
    baglanti = sqlite3.connect(DB_ADI)
    imlec = baglanti.cursor()
    imlec.execute("SELECT 1 FROM projeler WHERE ad = ?", (proje_adi,))
    sonuc = imlec.fetchone()
    baglanti.close()
    return sonuc is not None


def proje_kaydet(proje, ozet):
    baglanti = sqlite3.connect(DB_ADI)
    imlec = baglanti.cursor()
    imlec.execute("""
        INSERT OR IGNORE INTO projeler (ad, kategori, kaynak, tvl, url, ozet)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (proje["ad"], proje["kategori"], proje["kaynak"], proje["tvl"], proje["url"], ozet))
    baglanti.commit()
    baglanti.close()


def defillama_adaylarini_cek(limit=20):
    url = "https://api.llama.fi/protocols"
    projeler = requests.get(url, timeout=10).json()
    adaylar = []

    for proje in projeler:
        ad = proje.get("name") or ""
        ad_kucuk = ad.lower()
        symbol = proje.get("symbol")
        tvl = proje.get("tvl") or 0
        kategori = proje.get("category") or "DeFi"

        if (
            (symbol == "-" or not symbol)
            and tvl > 10_000_000
            and kategori not in HARIC_KATEGORILER
            and not any(k in ad_kucuk for k in HARIC_KELIMELER)
        ):
            adaylar.append({
                "ad": ad,
                "kategori": kategori,
                "kaynak": "DefiLlama",
                "tvl": tvl,
                "aciklama": proje.get("description", "Açıklama yok"),
                "url": proje.get("url")
            })

    adaylar.sort(key=lambda x: x["tvl"], reverse=True)
    return adaylar[:limit]


def rss_firsatlarini_cek(limit=6):
    firsatlar = []
    for rss_url in RSS_KAYNAKLARI:
        try:
            # 10 saniye zaman aşımı ile çek (takılmayı önler)
            cevap = requests.get(rss_url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
            akis = feedparser.parse(cevap.content)
            for girdi in akis.entries:
                baslik = girdi.get("title", "")
                ozet_metin = girdi.get("summary", "")
                birlesik = f"{baslik} {ozet_metin}".lower()

                if any(kelime in birlesik for kelime in AIRDROP_KELIMELERI):
                    firsatlar.append({
                        "ad": baslik[:90],
                        "kategori": "Airdrop Haber",
                        "kaynak": "RSS Haber",
                        "tvl": 0,
                        "aciklama": ozet_metin[:500],
                        "url": girdi.get("link", "")
                    })
                    if len(firsatlar) >= limit:
                        return firsatlar
        except Exception as e:
            print(f"RSS hatası ({rss_url}): {e}")
    return firsatlar


def ozetle(proje):
    tvl_bilgi = f"${proje['tvl']:,.0f}" if proje["tvl"] > 0 else "Belirtilmemiş (Haber/Testnet)"

    if proje["kaynak"] == "DefiLlama":
        filtre_kurali = """
        Bu proje DefiLlama verilerine göre henüz kendi token'ı çıkmamış bir DeFi protokolüdür.
        Sadece eğer bu proje açıkça bir merkezi borsa, wrapped varlık (WBTC vb.) veya airdrop ihtimali sıfır olan kurumsal bir bankacılık ürünü ise sadece tek kelime olarak ALAKASIZ yaz.
        Bunun dışındaki tüm DeFi protokollerini kesinlikle eleme ve aşağıdaki 3 başlıkla özetle.
        """
    else:
        filtre_kurali = """
        1. ÖNCE KARAR VER: Bu haber gerçekten bir airdrop, testnet, puan/ödül kampanyası veya yeni token dağıtımı (TGE) duyurusu mu?
        - Eğer sadece genel piyasa haberi (BTC/ETH fiyat hareketi), borsa lisansı, regülasyon veya hack haberi ise BAŞKA HİÇBİR ŞEY YAZMA, sadece tek kelime olarak şunu yaz: ALAKASIZ
        """

    prompt = f"""
    Sen kripto airdrop analistisin.
    {filtre_kurali}

    Özet formatı (sadece şu 3 başlığı kullanarak çok kısa ve net Türkçe cevap ver):
    - Ne İşe Yarar / Olay Nedir: (1-2 cümle)
    - Neden Dikkat Çekiyor: (1 cümle)
    - Olası Airdrop İçin Ne Yapılabilir: (1-2 kısa madde)

    Başlık/Proje: {proje['ad']}
    Kategori: {proje['kategori']}
    Kaynak: {proje['kaynak']}
    Kilitli Değer (TVL): {tvl_bilgi}
    İngilizce Detay: {proje['aciklama']}
    """
    interaction = client.interactions.create(
        model="gemini-3.5-flash-lite",
        input=prompt
    )
    return interaction.output_text.strip()

def tek_proje_isle(p):
    try:
        ozet = ozetle(p)
        if not ozet or ozet.upper().startswith("ALAKASIZ"):
            print(f"[AI ELEDİ] {p['ad']}")
            return None
        print(f"[EKLENDİ] {p['ad']}")
        return (p, ozet)
    except Exception as e:
        print(f"Özetleme hatası ({p['ad']}): {e}")
        return None


def yeni_firsatlari_tara():
    veritabani_hazirla()
    eklenen_sayisi = 0

    tum_adaylar = defillama_adaylarini_cek(limit=5) + rss_firsatlarini_cek(limit=6)
    yeni_adaylar = [p for p in tum_adaylar if not proje_kayitli_mi(p["ad"])]

    # En fazla 5 projeyi AYNI ANDA (paralel) analiz et
    with ThreadPoolExecutor(max_workers=5) as executor:
        sonuclar = list(executor.map(tek_proje_isle, yeni_adaylar))

    for sonuc in sonuclar:
        if sonuc:
            proje, ozet = sonuc
            proje_kaydet(proje, ozet)
            eklenen_sayisi += 1

    return eklenen_sayisi


if __name__ == "__main__":
    eklenen = yeni_firsatlari_tara()
    print(f"Tarama bitti! {eklenen} yeni fırsat eklendi.")