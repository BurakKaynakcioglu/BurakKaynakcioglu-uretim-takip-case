"""CSV kolon eşleme ve sabitler.

Sağlanan production_data.csv'de header satırı bozuk (cp1254 + kaynak veride bazı
Türkçe karakterler literal '?' olmuş). Bu yüzden kolonları İSME göre değil
POZİSYONA göre eşliyoruz — 18 kolonun sırası veri sözlüğüyle sabittir.
"""

# Veri sözlüğündeki 18 kolonun sırası -> iç (canonical) alan adları
CANONICAL_COLUMNS = [
    "record_id",        # 1  int
    "tarih",            # 2  date
    "is_emri_no",       # 3  string (302 ile başlayan 10 hane)
    "is_merkezi_no",    # 4  string
    "is_merkezi_adi",   # 5  string
    "is_istasyon_adi",  # 6  string (makine kodu, örn IMM-2700-3)
    "stok_adi",         # 7  string (ürün)
    "vardiya",          # 8  int (1/2/3)
    "availability",     # 9  float A (%)
    "performance",      # 10 float P (%)
    "quality",          # 11 float Q (%)
    "oee",              # 12 float (%)
    "calisma_sure",     # 13 float (dk)
    "durus_sure",       # 14 float (dk)
    "planli_durus",     # 15 float (dk)
    "plansiz_durus",    # 16 float (dk)
    "uretilen",         # 17 int
    "hatali",           # 18 int
]

# Kullanıcıya/raporlara gösterilecek okunabilir başlıklar
DISPLAY_LABELS = {
    "record_id": "Kayıt No",
    "tarih": "Tarih",
    "is_emri_no": "İş Emri No",
    "is_merkezi_no": "İş Merkezi No",
    "is_merkezi_adi": "İş Merkezi Adı",
    "is_istasyon_adi": "İş İstasyonu",
    "stok_adi": "Stok Adı",
    "vardiya": "Vardiya",
    "availability": "A (Kullanılırlık)",
    "performance": "P (Performans)",
    "quality": "Q (Kalite)",
    "oee": "OEE",
    "calisma_sure": "Çalışma Süresi",
    "durus_sure": "Duruş Süresi",
    "planli_durus": "Planlı Duruş",
    "plansiz_durus": "Plansız Duruş",
    "uretilen": "Üretilen Miktar",
    "hatali": "Hatalı Miktar",
}

# Sayısal alanlar (negatif/aralık kontrolleri için)
NUMERIC_FIELDS = [
    "availability", "performance", "quality", "oee",
    "calisma_sure", "durus_sure", "planli_durus", "plansiz_durus",
    "uretilen", "hatali",
]

# Negatif olamayacak alanlar
NON_NEGATIVE_FIELDS = NUMERIC_FIELDS  # hepsi fiziksel olarak >= 0 olmalı

VALID_SHIFTS = {1, 2, 3}

# Kayıt durumları
STATUS_CLEAN = "clean"        # validasyondan sorunsuz geçti
STATUS_SUSPECT = "suspect"    # uyarı/incele (warn) var
STATUS_REJECTED = "rejected"  # hard hata (reject) — API'ye gitmez
STATUS_FIXED = "fixed"        # kullanıcı düzeltti, temiz sayılır
