// All user-facing strings live here so the UI stays in Bahasa Indonesia (PRD F9).

export const TEXT = {
  idle: "Hasil akan muncul di sini setelah Anda memilih gambar.",
  loading: "Menganalisis gambar.",
  unsupportedType: "Format berkas tidak didukung. Gunakan gambar JPEG atau PNG.",
  timeout: "Server tidak merespons dalam 30 detik. Silakan coba lagi.",
  network: "Tidak dapat terhubung ke server. Periksa koneksi Anda, lalu coba lagi.",
  generic: "Permintaan tidak dapat diproses. Silakan coba lagi.",
  // Used only when the response carries no Indonesian `detail`, e.g. a platform-level 413.
  status: {
    413: "Ukuran berkas terlalu besar. Gunakan gambar yang lebih kecil.",
    415: "Format berkas tidak didukung. Gunakan gambar JPEG atau PNG.",
    422: "Gambar tidak dapat diproses. Pastikan berkas tidak rusak dan sisi terpendeknya minimal 128 piksel.",
    500: "Terjadi kesalahan pada server. Silakan coba lagi.",
    504: "Server terlalu lama merespons. Silakan coba lagi.",
  },
  bandLevel: (index, total) => `Tingkat ${index + 1} dari ${total}`,
  observedPrefix: "Pada data uji, ",
  observedSuffix: " gambar di kelompok ini memang pneumonia.",
  observedMissing: "Data uji untuk kelompok ini belum cukup untuk menghitung angka ini.",
  camOn: {
    alt: "Rontgen yang sudah dipotong tepinya, dengan peta perhatian model berwarna di atasnya",
    caption:
      "Warna merah menandai area yang paling memengaruhi model, dan itu belum tentu lokasi penyakit. Tepi gambar sudah dipotong seperti saat pelatihan.",
  },
  camOff: {
    alt: "Rontgen asli yang Anda pilih, tanpa peta perhatian",
    caption: "Gambar asli yang Anda pilih, tanpa peta perhatian.",
  },
  previewCaption: (name) => `Berkas ${name}`,
};

// Indonesian rendering of metadata.json `limitations`, item for item and in the same order.
// tests/test_frontend.py fails if the count drifts from the shipped metadata.
export const LIMITATIONS_ID = [
  "Ini demo riset, bukan alat diagnosis.",
  "Semua data berasal dari satu rumah sakit di Guangzhou, dari anak usia 1 sampai 5 tahun. Model belum diuji dengan data dari tempat lain.",
  "Skor pada data validasi hampir sempurna, dengan AUC mendekati 1, tetapi lebih rendah pada data uji. Ini terjadi karena data validasi diambil dengan cara yang sama seperti data latih, jadi skor validasi terlihat lebih bagus dari kenyataannya.",
  "Ukuran gambar saja sudah cukup untuk mendapat ROC-AUC tinggi. Versi 1 banyak bergantung pada tepi gambar dan penanda di film. Versi 2 mengurangi ketergantungan ini, tetapi belum menghilangkannya.",
  "Batas setiap tingkat dan kalibrasi skor ditentukan dari data uji yang sama dengan yang dilaporkan di sini, memakai cross-fitting. Artinya data uji dibagi dua menurut pasien, batas dihitung dari satu bagian lalu diuji di bagian lain, dan sebaliknya. Nilai AUC bisa bergeser sekitar 0,015 setiap kali model dilatih ulang.",
];

export const INFO_TEXT = {
  loadFailed: "Data evaluasi gagal dimuat. Muat ulang halaman untuk mencoba lagi.",
  originalTextNote: "Teks asli, terjemahan belum tersedia.",
  notAvailable: "tidak ada",
  notEnoughData: "belum cukup data",
  shipped: "Dipakai di demo ini",
  models: [
    ["v2", "Versi 2, hanya bagian tengah gambar"],
    ["v1", "Versi 1, seluruh gambar"],
    ["v1_edges_masked", "Versi 1, tepi gambar ditutup hitam"],
    ["size_only", "Hanya dari ukuran gambar"],
  ],
  // One plain paragraph built from /api/model-info; a sentence is left out when its number is missing.
  evaluationSummary: ({ total, auc, sensitivity, specificity, v1Share, v2Share, sizeOnlyAuc }) =>
    [
      `Model diuji pada ${total} rontgen yang tidak dipakai saat pelatihan.`,
      sensitivity && specificity
        ? `Dari gambar yang memang pneumonia, ${sensitivity} dikenali dengan benar. Dari gambar paru normal, ${specificity} dikenali dengan benar.`
        : "",
      `Skor ROC-AUC-nya ${auc}, dengan 0,5 berarti menebak dan 1 berarti selalu benar.`,
      v1Share && v2Share
        ? `Dari eksperimen, versi pertama model ternyata banyak melihat tepi gambar dan label film, bukan paru. Versi yang dipakai sekarang memotong tepi gambar, sehingga ${v2Share} perhatiannya jatuh di area dada, naik dari ${v1Share}.`
        : "",
      sizeOnlyAuc
        ? `Meski begitu, model yang hanya melihat ukuran gambar pun bisa mencapai ROC-AUC ${sizeOnlyAuc}, jadi data ini masih bisa ditebak tanpa melihat paru.`
        : "",
      "Semua data juga berasal dari satu rumah sakit dan belum diuji di tempat lain.",
    ]
      .filter(Boolean)
      .join(" "),
  camShare: (v1, v2) =>
    `Pada gambar pneumonia di data uji, versi 1 menaruh ${v1} perhatiannya di area dada bagian tengah, dan versi 2 menaruh ${v2}. Sisanya jatuh di luar area itu, termasuk tepi gambar tempat penanda dan label film berada.`,
  camShareMissing: "Data sebaran perhatian model tidak tersedia.",
  bandRow: (index, label) => `${index + 1}. ${label}`,
};

// The sample gallery and its verdict are in English (lang="en" in index.html).
export const SAMPLE_TEXT = {
  labels: { NORMAL: "Normal", PNEUMONIA: "Pneumonia" },
  thumbAlt: (index) => `Chest X-ray sample ${index + 1}`,
  actual: (label) => `Actual label: ${label}`,
  outcome: {
    NORMAL: {
      true: "Correct. The model found no sign of pneumonia in this normal image.",
      false: "Incorrect. The model flagged this normal image.",
    },
    PNEUMONIA: {
      true: "Correct. The model flagged this pneumonia image.",
      false: "Incorrect. The model missed the pneumonia in this image.",
    },
  },
  loadFailed: "The sample image could not be loaded. Please try again.",
};

export const NAV_TEXT = {
  open: "Buka menu",
  close: "Tutup menu",
};
