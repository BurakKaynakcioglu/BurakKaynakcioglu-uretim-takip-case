# 04 — Frontend ve Test

## Frontend (React + Vite + TypeScript + MUI + Recharts + TanStack Query)
- **5 sayfa:** İçe Aktar (drag&drop, önizleme, progress, özet rapor), Dashboard (KPI + 4
  grafik), Filtre & Sorgu (anlık/debounced filtre, DataGrid, Excel export), Validasyon (sorun
  grid'i, sistemik uyarı, düzelt/reddet/onayla dialog'u + audit trail), API Gönderim
  (endpoint/key bilgisi, agrega birimler, senkronize, sonuç, geçmiş).
- **Dev kolaylığı:** Vite `server.proxy` ile `/api/*` → `http://localhost:8000`; CORS
  yapılandırması gerekmez, "3 komuttan az" hedefiyle uyumlu.
- **Tip güvenliği:** backend yanıtları `src/api/client.ts` içinde tiplenmiş; `npm run build`
  (tsc + vite) temiz geçer.

## Test stratejisi
- **pytest** (21 test): validasyon birim + gerçek dataset entegrasyonu (adet sabitleme),
  API client (agregasyon, idempotency, retry, 401 abort).
- **httpx.MockTransport** ile API mock — gerçek ağ yok, ek bağımlılık yok.

## Karşılaşılan sorunlar ve çözümleri (dürüstlük)
1. **Submission pending durumunda takılı kalıyordu:** Gönderim başarılı (HTTP 200) olduğunda
   bile bazen yanıt gövdesi boş geliyordu. Kod yanıtı okumaya çalışırken hata veriyordu ve
   kaydın durumu "pending"de kalıyordu. Çözüm: yanıt boş mu diye kontrol ekledik; boşsa
   "success" yazmak yerine "failed" olarak işaretlenip hata mesajı kaydediliyor.

2. **Aynı veri birden fazla kez gönderiliyordu:** Kullanıcı "Senkronize Et" butonuna arka
   arkaya iki kez bastığında, her iki istek de aynı submission'ı "pending" görüp HTTP
   gönderiyordu; API'de çift kayıt oluşuyordu. Çözüm: gönderim 3 fazlı tasarıma alındı —
   tüm DB sorguları önce biter, HTTP sonra çalışır; iki eş zamanlı istek aynı veriyi
   işleyemez.

3. **Retry bekleme süresi doğru artmıyordu:** API hata verip tekrar denediğimizde bekleme
   süresi her denemede katlanması gerekirken hep aynı kalıyordu. Çözüm: `2 ** attempt`
   formülünde `attempt` değişkeni her denemede 0, 1, 2... şeklinde doğru artıyor; ilk
   denemede 1x, ikincide 2x, üçüncüde 4x bekliyor.

4. **Yeni kayıt oluşturunca `attempts` alanı None kalıyordu:** SQLAlchemy'de nesne oluşturulunca
   veritabanındaki default değerler hemen atanmıyor; `db.commit()` sonrasına kadar `None`
   kalıyor. Ardından `None + 1` yapmaya çalışınca hata veriyordu. Çözüm: nesne oluştururken
   `attempts=0, status="pending"` açıkça yazıldı.

5. **Dashboard'daki OEE değeri gerçek dışı çıkıyordu (örn. 618):** Validasyonda reddedilen
   kayıtlar (imkânsız derecede yüksek OEE değerleri taşıyan) KPI hesaplamasına dahil
   ediliyordu. Çözüm: dashboard sorgusu çalışırken `rejected` statüsündeki kayıtlar otomatik
   olarak dışarıda bırakıldı.

6. **Aynı (tarih, vardiya) için iki kez DB kaydı oluşabiliyordu:** Çok nadir de olsa eş
   zamanlı iki işlem aynı submission'ı "yok" görüp ikisini de eklemeye çalışıyordu; veritabanı
   unique constraint hatası veriyordu. Çözüm: Faz 1'de her birim için önce kayıt var mı
   sorgulanıyor, varsa üzerine yazılıyor, yoksa yeni oluşturuluyor; tablodaki
   `UNIQUE(production_date, shift)` kısıtı da DB seviyesinde çift kaydı engelliyor.

7. **422 hatası geldiğinde sebebi görünmüyordu:** API gönderilen veriyi geçersiz bulup 422
   döndürdüğünde, yanıt içindeki açıklama (`detail` alanı) okunmuyordu; loglarda sadece
   "422 hatası" yazıyordu, nedenini anlamak mümkün değildi. Çözüm: `_safe_detail()` fonksiyonu
   eklendi; yanıttan `detail` alanını okuyor, JSON parse edemezse ham metni yazıyor — her
   durumda anlamlı bir mesaj loglara düşüyor.

8. **CSV'deki boş hücreler None yerine NaN olarak geliyordu:** pandas varsayılan olarak boş
   hücreleri ve "NA", "N/A" gibi değerleri otomatik `NaN`'a çeviriyor. Bu yüzden bazı boş
   alanlar `None` yerine `float('nan')` olarak geliyordu ve sonraki tip kontrollerinde
   beklenmedik sonuçlar üretiyordu. Çözüm: `read_csv()` çağrısına `keep_default_na=False`
   eklendi; boş hücreler boş string olarak kalıyor, `_parse_number()` bunu `None`'a çeviriyor.

9. **Kolona isimle erişince hiçbir veri gelmiyordu:** CSV header'ı cp1254 encoding'den kaynaklı
   bozuk Türkçe karakterler içerdiğinden (`?` olmuş), pandas kolonlara isimle erişmeye
   çalışınca eşleşme bulamıyordu; tüm satırlar boş geliyordu. Çözüm: kolonlara isimle değil
   pozisyona göre erişildi — `df.columns = CANONICAL_COLUMNS` ile orijinal header
   tamamen değiştirilip standart isimler atandı.

10. **Validasyon çalışırken kayıt ID'leri `None` geliyordu:** Cross-row validasyon,
    kayıt ID'lerine ihtiyaç duyuyordu ama SQLAlchemy'de `db.add()` sonrası ID'ler hemen
    atanmıyor; commit ya da flush bekliyor. Bu yüzden validasyon sırasında `model.id` her
    zaman `None` çıkıyordu. Çözüm: tüm kayıtlar `db.add()` ile eklendikten sonra
    `db.flush()` çağrıldı; bu sayede commit'e gerek kalmadan ID'ler atanıyor.

11. **Yükleme başarısız olunca "Yükle" butonu tekrar aktif olmuyordu:** Upload işlemi
    hata verdiğinde `setBusy(false)` çağrılmıyordu; buton "loading" durumunda kalıp
    kullanıcı tekrar dosya yükleyemiyordu. Çözüm: `setBusy(false)` çağrısı `finally`
    bloğuna taşındı — başarılı da olsa hatalı da olsa buton her zaman serbest kalıyor.

12. **Gönderim sonrası tablo güncellenmiyordu:** "Senkronize Et" başarıyla tamamlandıktan
    sonra sayfadaki birim listesi ve geçmiş tablosu eski veriyi göstermeye devam ediyordu;
    kullanıcı sayfayı yenilemek zorunda kalıyordu. Çözüm: mutation'ın `onSuccess` callback'ine
    `invalidateQueries` eklendi; gönderim tamamlanınca `submitunits` ve `submithist`
    sorguları otomatik yenileniyor.

