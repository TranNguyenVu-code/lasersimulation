# 🔬 Mô phỏng nhiệt độ trong da khi triệt lông bằng laser

Công cụ web (Streamlit) đi kèm dự án KHKT **"Mô phỏng nhiệt độ trong da và xây dựng công cụ đề xuất
thông số laser triệt lông an toàn theo tông da"** — lĩnh vực Kỹ thuật Y sinh.

> ⚠️ Chỉ phục vụ học tập và nghiên cứu. **Không** dùng để chọn thông số điều trị trên người.

## Chạy trên máy

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Trình duyệt sẽ mở `http://localhost:8501`. Mỗi lần mô phỏng mất khoảng 0,3–2 giây với lưới 10 µm.

## Đưa lên mạng miễn phí (Streamlit Community Cloud)

1. Đẩy toàn bộ thư mục này lên một kho GitHub công khai.
2. Vào https://share.streamlit.io → **New app** → chọn kho, nhánh `main`, file `app.py` → **Deploy**.
3. Mở thẻ **🧪 Phổ hấp thụ** → bấm **🌐 Tải dữ liệu gốc từ OMLC** một lần trên máy rồi commit thư mục `data/`
   để bản triển khai có sẵn bảng gốc.

## Các thẻ của ứng dụng

| Thẻ | Nội dung | Tương ứng trong báo cáo |
|---|---|---|
| Chỉ số chính + kết luận tự động | T max thượng bì, T max mép hành lông, F_min, F_max, W | Bảng 5 |
| 🔥 Bản đồ nhiệt | Trường nhiệt 2D, đường 60/65 °C, thanh trượt thời gian, phóng to thượng bì, φ(z) | Hình 6 |
| 📈 Theo thời gian | Nhiệt độ mép/tâm hành lông, thượng bì, thân lông; thời gian hồi nhiệt | Hình 7 |
| 🌈 So sánh bước sóng | 4 laser cùng thông số, khoảng [F_min, F_max], W | Mục 3.3 |
| 🗺️ Bản đồ cửa sổ an toàn | Quét tông da × bước sóng × độ rộng xung × làm mát | Hình 8, Bảng 7 |
| ⏱️ Độ rộng xung | W và F_min theo τ | Hình 9 |
| 🎯 Ngưỡng sắc tố da | f_mel tối đa còn W ≥ 1 (chia đôi) | Hình 10 |
| 🔬 Độ nhạy | 11 biến thể giả định | Bảng 8 |
| ✅ Kiểm chứng | Bảo toàn năng lượng, nghiệm giải tích, hội tụ lưới, đối chiếu [5] | Bảng 6 |
| 🧪 Phổ hấp thụ | Melanin, nền da, máu (bảng Prahl), nước (Hale & Querry) | Hình 3 |
| 📖 Mô hình | Phương trình (1)–(4), máy tính thời gian hồi nhiệt, hạn chế | Mục 3.1 |
| 📚 Nguồn dữ liệu | Mọi thông số → nguồn, DOI, liên kết; tải CSV/JSON | Bảng 4 |

Mọi bảng/đồ thị đều có nút tải CSV để đưa vào báo cáo.

## Nguồn dữ liệu (đều là nguồn đã công bố)

| Mã | Nguồn | Dùng cho |
|---|---|---|
| [4] | Jacques S.L. (1998), *Skin optics*, OMLC — https://omlc.org/news/jan98/skinoptics.html | Phổ melanin, nền da, f_mel theo tông da, bề dày thượng bì |
| [5] | Svaasand & Nelson (2004), *J. Biomed. Opt.* 9(2):353 — doi:10.1117/1.1646174 | Máu, tán xạ, hằng số nhiệt, ngưỡng 60/65 °C, làm mát, số liệu kiểm chứng |
| [7] | Prahl S. (1999), OMLC — https://omlc.org/spectra/hemoglobin/summary.html | Phổ HbO₂/Hb (tải file gốc) |
| [7] | Hale & Querry (1973), *Appl. Opt.* 12(3):555 — https://omlc.org/spectra/water/data/hale73.txt | Phổ nước (tải file gốc) |
| [2], [3] | Anderson & Parrish (1983) *Science*; Altshuler và cs. (2001) *Lasers Surg. Med.* | Nguyên lý quang nhiệt chọn lọc, thời gian hồi nhiệt |
| [6] | Kim và cs. (2014), *Lasers Med. Sci.* — doi:10.1007/s10103-014-1584-6 | Đối chiếu định tính |
| [1] | Vinmec (2019) | Bước sóng laser thông dụng |

Các giá trị **giả định** (bán kính thân lông 40 µm, độ sâu hành lông 3 mm, hệ số màu lông) được đánh dấu "GĐ"
và kiểm tra trong thẻ Độ nhạy.

## Cấu trúc mã

```
app.py               giao diện Streamlit
core/params.py       thông số + công thức phổ của Jacques, kèm khóa nguồn
core/sources.py      danh mục tài liệu (trích dẫn, DOI, URL)
core/thermal.py      mô hình ánh sáng (pt. 1–2) + bộ giải nhiệt trụ đối xứng (pt. 3)
core/analysis.py     F_min, F_max, W, quét tham số, ngưỡng f_mel, độ nhạy
core/validation.py   4 phép kiểm chứng
core/spectra.py      tải và phân tích file gốc từ OMLC (có bộ nhớ đệm trong data/)
tests/test_core.py   kiểm thử tự động
```

## Kết quả tái lập (lưới 10 µm, xung 100 ms, có làm mát)

| Tông da | Ruby 694 | Alexandrite 755 | Diode 800 | Nd:YAG 1064 |
|---|---|---|---|---|
| Da sáng | 22,4–66,4 | 24,9–82,8 | 27,1–95,9 | 46,2–178,1 |
| Da trung bình | không có (25,5 > 22,4) | 27,5–28,3 | 29,4–33,3 | 47,7–73,4 |
| Da sẫm | không có | không có | không có | không có (50,4 > 37,2) |

Ngưỡng f_mel tối đa (100 ms): 11,9 / 14,0 / 15,4 / 22,0 %; (200 ms): 14,7 / 17,3 / 19,2 / 28,9 %.
