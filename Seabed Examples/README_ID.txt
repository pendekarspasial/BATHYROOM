BATHYROOM 2.0.1    /    SEABED EXAMPLES
15 survei sintetis untuk latihan dan pengujian SBES

MULAI DALAM TIGA LANGKAH

1. Buka Seabed Atlas.pdf untuk membandingkan bentuk ideal dan profil tiap skenario.
   Warna mengikuti rentang kedalaman masing-masing panel. Sumbu lokal dalam meter.
2. Pilih satu ZIP di subfolder 01 sampai 05 dari New project > Survey file. Biarkan ZIP tersebut
   tetap terkompresi. Jangan pilih folder induk. Pilih direktori hasil terpisah.
3. Pilih preset sesuai tabel, Main direction NS, order 1a dan radius 2 m.
   Klik Process survey. Pengaturan TVU ini hanya untuk mereproduksi Results.csv.
   Contoh pertama yang mudah diperiksa ialah L2 Open shelf.zip.

Folder   Preset             Kode    Spasi Main    Koridor ±    Ambang Z
01       Low relief         L1–L3      40 m        12,0 m        0,25 m
02       Reef & rock        R1–R3       5 m         1,5 m        0,25 m
03       Mobile sand        S1–S3      30 m         9,0 m        0,25 m
04       Steep slopes       W1–W3      15 m         4,5 m        0,25 m
05       Shallow channels   C1–C3      10 m         3,0 m        0,50 m

CARA MENGUJI

• L2. Periksa lintasan M02 yang bergeser halus hingga sekitar batas koridor.
  Bandingkan dengan garis Plan. M05 mengandung jeda tambahan 8 detik.
• R3. Bandingkan profil melintang alur dengan lonjakan tunggal pada daftar
  Methods/Events.csv dengan filter ID R3. Relief alami dapat melebihi ambang residual lokal.
• S3. Ikuti Main dengan Along track. Riak kecil dapat menghilang pada grid kasar.
  Profil pengamatan lebih tepat untuk mengecek bentuk berskala 10 m.
• W3. Periksa perubahan kemiringan yang tajam di kaki dan bibir lereng.
  Sembilan observasi tanpa spike ikut ditandai pada dua kanal (2 D1 dan 7 D2).
• C3. Periksa semua crossing pada C03.EDT, terutama ΔZ. Seluruh C03.EDT pada
  KELIMA kasus bernomor 3 diberi bias +0,65 m pada kedua kanal. Bias satu jalur
  bisa lolos uji lonjakan lokal maupun skrining TVU. Periksa juga profil.
  Kode C3 adalah nama skenario, sedangkan C03.EDT adalah nama lintasan Cross.

Setiap ZIP berisi 13–17 Main dan 4 Cross dalam format FTP ALL 2, dengan rencana
PTS serta waktu simulasi. Main dan Cross direkam pada dua tanggal berbeda.
Semua koordinat menggunakan EPSG 32749 secara fiktif. Kedalaman positif ke bawah.
Tidak ada lokasi survei yang direkonstruksi. Jangan gunakan untuk navigasi.

BERKAS PEMERIKSAAN

Presets.csv berisi parameter aktual. Methods/Legacy_1_2.csv menyimpan set lama.
Results.csv memuat 2 baris per survei, D1 dan D2. Records dan EDT tidak boleh
dijumlahkan lintas kanal untuk menghitung jumlah rekaman dan file unik.
Methods/Events.csv berisi ID survei, nomor baris fisik EDT mulai 1, kanal, jenis kejadian,
besar spike bertanda dan kedalaman ideal sebelum seluruh galat. Kanal 0 berarti
keduanya. no_depth menandai flag pada dua kanal. fallback menandai D1 yang
memerlukan D2. Bias C03, pergeseran jalur dan jeda waktu dijelaskan di atas
dan tidak diulang dalam daftar kejadian per titik.

Baca Methods/Dasar_dan_referensi.txt sebelum menggunakan preset di lapangan.
Ambang Z mengukur residual lokal, berbeda dari TVU. Uji sintetis tidak membuktikan
akurasi lapangan. Gunakan Advanced settings bila spasi, noise atau bentuk berbeda.
