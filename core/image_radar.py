"""
Görsel ve Yüz Tanıma (Reverse Image / Face Search) Modülü
Farklı bir kullanıcı adıyla açılsa dahi sizin fotoğrafınızı veya yüzünüzü kullanan
sahte hesapları tespit etmek için tersine görsel arama bağlantıları ve entegrasyonu sağlar.
"""

import urllib.parse
from typing import List, Dict

class ImageRadar:
    def __init__(self, image_urls: List[str] = None):
        self.image_urls = image_urls or []

    def get_reverse_search_links(self, image_url: str) -> Dict[str, str]:
        """Verilen bir profil fotoğrafı için popüler görsel arama motorlarına hazır sorgu linkleri üretir."""
        raw = str(image_url or "").strip()
        links: Dict[str, str] = {}
        parsed = urllib.parse.urlparse(raw) if raw else None
        if parsed and parsed.scheme in ("http", "https") and parsed.hostname:
            encoded = urllib.parse.quote(raw, safe="")
            links["Google Lens"] = f"https://lens.google.com/uploadbyurl?url={encoded}"
            links["Yandex Görsel (Yüz Tanıma Çok Güçlü)"] = f"https://yandex.com/images/search?rpt=imageview&url={encoded}"
            links["Bing Visual Search"] = f"https://www.bing.com/images/search?view=detailv2&iss=sbi&FORM=SBIHMP&sbisrc=UrlPaste&q=imgurl:{encoded}"
        links["FaceCheck.ID (Yapay Zeka Yüz Tanıma)"] = "https://facecheck.id/"
        links["PimEyes (Global Yüz Dedektifi)"] = "https://pimeyes.com/"
        return links

    def get_guide_text(self) -> str:
        return (
            "💡 FARKLI İSİMLE AÇILIP FOTOĞRAFINIZIN KULLANILDIĞI DURUMLAR İÇİN:\n"
            "1. FaceCheck.ID veya PimEyes:\n"
            "   Bu servisler yüz biyometrisi ile çalışır. Kullanıcı adınızı bilmeseler bile "
            "   fotoğrafınızı yüklediğinizde internetteki ve sosyal medyadaki tüm kopyalarınızı listeler.\n"
            "2. Yandex Images & Google Lens:\n"
            "   Profil resminizi bu motorlara verdiğinizde, aynı fotoğrafı avatar yapmış sahte hesapları bulur.\n"
        )
