# REPORT: Thuật toán và mô hình trong IT Market

Tài liệu mô tả đúng theo mã nguồn (đã gồm bước 6 của `PLAN_PHAN_TICH_CV.md`).

## 0. Tổng quan

| Phần | Kỹ thuật | Có dùng LLM? | File chính |
| --- | --- | --- | --- |
| Cào tin từ URL TopCV, VietnamWorks | Gemini với công cụ URL Context | **Có** | `it_market/gemini.py` |
| Cào tin từ API/feed, nhập dữ liệu có sẵn | Regex, từ điển | Không | `it_market/sources.py`, `jd.py`, `extract.py`, `import_*.py` |
| Làm sạch và thống kê tin | Luật chuẩn hóa, đếm tần suất | Không | `analysis/preprocess.py`, `cv_analysis.py` |
| Đọc CV | Regex, từ điển, cosine có trọng số IDF | Không | `analysis/cv_reader.py`, `salary_site/app.py` |
| Chấm CV, gợi ý tin, gợi ý sửa | Công thức điểm theo luật | Không | `cv_score.py`, `cv_jobs.py`, `cv_advice.py` |
| Dự đoán lương | Random Forest (scikit-learn) | Không | `analysis/model.py` |

Khi người dùng phân tích CV, không có LLM hay API ngoài nào được gọi. Kết quả lặp lại được (riêng số năm tính từ mốc "hiện tại" thay đổi theo ngày) và giải thích được bằng công thức.

## 1. LLM: đọc tin bằng Gemini

Chỉ dùng cho nguồn không có API, khi người dùng cung cấp danh sách URL và `GEMINI_API_KEY`.

- **Model:** `gemini-2.5-flash-lite` (tắt thinking). Nếu API trả 403 hoặc 404 thì thử `gemini-3.1-flash-lite`. Lỗi hạn mức (429) thì dừng.
- **Đầu vào:** prompt tiếng Việt kèm tối đa 5 URL mỗi yêu cầu, công cụ `urlContext`, `temperature = 0`, `maxOutputTokens = 1200`.
- **Đầu ra:** mảng JSON gồm `id, title, company, location, skills, experience_raw, salary_raw, posted_at`.
- **Kiểm soát đầu ra:** chỉ nhận tin mà metadata xác nhận đã tải đúng URL; prompt yêu cầu bỏ qua chỉ dẫn nằm trong trang; `id` lạ bị loại.
- **Phần không giao cho LLM:** nhóm vị trí, lương và kinh nghiệm được chuẩn hóa lại bằng regex.
- **Cache:** kết quả đọc được lưu trong SQLite để không gửi lại liên tục (xem `README.md`).

## 2. Xử lý và phân tích tin tuyển dụng

### 2.1 Trích xuất từ tin

- **Nhóm vị trí:** so chức danh đã bỏ dấu với danh sách regex theo thứ tự ưu tiên, lấy nhóm khớp đầu tiên. Chức danh thuộc kinh doanh, tuyển dụng, thiết kế đồ họa... bị loại.
- **Kỹ năng từ mô tả:** dò một danh sách thuật ngữ cố định (`TECH_TERMS` trong `jd.py`).
- **Kinh nghiệm và lương:** regex đọc các dạng như "3+ năm", "1-2 years", "15 - 20 triệu", rồi đổi về năm và VND/tháng.
- **Bộ TiniX:** chọn tin theo chức danh và ngành; có luật bổ sung đòi thêm bằng chứng trong mô tả. Kỹ năng lấy bằng từ khóa trong yêu cầu, thiếu thì lấy từ mô tả.

### 2.2 Tiền xử lý (`run_pipeline`)

1. Loại tin ngoài Việt Nam.
2. Chuẩn hóa kỹ năng bằng bảng đồng nghĩa (`reactjs` → `react`), tách ô chứa nhiều kỹ năng (`html/css`). Không gộp framework vào ngôn ngữ.
3. Bỏ tin trùng theo chức danh, công ty, địa điểm, kỹ năng, lương và kinh nghiệm.
4. Tạo cột thành phố, cấp bậc (đoán từ chức danh), nhóm kinh nghiệm, lương trung điểm.

Số tin: 10.821 → 10.782 sau lọc và bỏ trùng → 9.705 tin IT → 5.882 tin đủ hai đầu lương và số năm.

### 2.3 Thống kê thị trường

- **Trên web** (`analyze_market`): trong một nhóm vị trí, đếm số tin yêu cầu từng kỹ năng, tính tứ phân vị (p25, trung vị, p75) của lương. Dưới 30 tin thì đánh dấu mẫu nhỏ.
- **Trên Streamlit:** top kỹ năng theo bộ lọc, heatmap tỷ lệ kỹ năng theo nhóm vị trí, và đếm cặp kỹ năng xuất hiện cùng nhau (trong 40 kỹ năng phổ biến nhất).

## 3. Phân tích CV

Luồng: tải CV → đọc và gợi ý hồ sơ → người dùng sửa và xác nhận → chấm điểm, gợi ý.

### 3.1 Lấy văn bản

PDF dùng `pypdf`, DOCX dùng `python-docx` (đoạn văn và bảng), TXT đọc UTF-8. Giới hạn 5 MB, PDF tối đa 15 trang. Không có OCR.

### 3.2 Đọc hồ sơ

- **Chia mục:** nhận tiêu đề tiếng Việt và tiếng Anh (Kinh nghiệm, Học vấn, Dự án, Kỹ năng...).
- **Kỹ năng:** so từ vựng lấy từ các tin (kỹ năng xuất hiện ít nhất 8 lần) và bảng đồng nghĩa. Từ dễ nhầm như `go`, `r`, `c` chỉ nhận khi nằm trong mục Kỹ năng.
- **Số năm kinh nghiệm:** ưu tiên con số CV tự ghi. Nếu không có thì cộng các khoảng thời gian, gộp đoạn chồng nhau, bỏ học vấn và dự án.
- **Chức danh, thành phố, cấp bậc:** regex trên các dòng đầu CV.

**Gợi ý nhóm vị trí** (`RoleSuggester`):

- Trọng số của kỹ năng *s*: `idf(s) = ln(N / n_s)`, với N là số tin có kỹ năng, n_s là số tin yêu cầu *s*.
- Mỗi nhóm vị trí là một vector: `(tỷ lệ tin trong nhóm có s) × idf(s)`, chuẩn hóa độ dài.
- CV là vector idf của các kỹ năng đang có. Điểm là cosine giữa hai vector.

Kỹ năng hiếm vì thế có trọng lượng cao hơn kỹ năng ở đâu cũng có. Nếu đầu CV ghi rõ chức danh thì nhóm đó được ưu tiên.

### 3.3 Chấm điểm (thang 100)

**Kỹ năng, 50 điểm**

1. Lấy các tin cùng nhóm vị trí có từ 3 kỹ năng trở lên.
2. Với mỗi tin: `tỷ lệ = số kỹ năng CV đáp ứng / số kỹ năng tin yêu cầu`.
3. `điểm = 50 × trung bình tỷ lệ của 20% tin khớp nhất`.

**Kinh nghiệm, 25 điểm**

`điểm = 25 × tỷ lệ tin cùng nhóm có số năm tối thiểu ≤ số năm của CV`

**Trình bày, 25 điểm**

| Tiêu chí | Điểm |
| --- | --- |
| Có email hoặc số điện thoại | 3 |
| Mục Học vấn | 3 |
| Mục Kinh nghiệm | 4 |
| Mục Dự án | 3 |
| Mục Kỹ năng | 4 |
| Link GitHub, GitLab, Behance hoặc portfolio | 4 |
| Dòng thành tích có số liệu (đủ 3 dòng được trọn) | 4 |

Phần này chỉ kiểm tra **có hay không**, không đánh giá nội dung hay dở. Không tải CV thì không có điểm trình bày và điểm tổng.

### 3.4 Gợi ý tin tương tự

```
điểm tin = 70 × khớp / (số kỹ năng của tin + 1)
         + 20 × độ hợp kinh nghiệm
         + 10 × cùng thành phố
```

- Độ hợp kinh nghiệm: 1 nếu đủ năm, giảm dần, bằng 0 khi thiếu từ 2 năm; 0,5 nếu không rõ.
- Tin không ghi số năm thì suy từ cấp bậc (Intern/Junior/Fresher 0, Senior 3, Lead/Manager 5).
- Cộng 1 vào mẫu số để tin ghi quá ít kỹ năng không dễ đứng đầu.
- Chỉ xét tin có từ 3 kỹ năng và khớp ít nhất 1; bỏ trùng theo chức danh và công ty; lấy 5 tin.

### 3.5 Gợi ý sửa CV

**Sửa được ngay:** kỹ năng có nhắc trong Dự án/Kinh nghiệm nhưng thiếu ở mục Kỹ năng; chữ viết tắt (`k8s`, `js`, `ts`...) chưa kèm tên đầy đủ; thiếu mục, liên hệ, link hoặc số liệu. Điểm tăng được tính bằng cách so với hồ sơ đạt trọn điểm.

**Cần học thêm:** lấy 5 kỹ năng phổ biến nhất của nhóm mà CV chưa có. Với mỗi kỹ năng, giả sử thêm vào rồi chấm lại để biết:

- điểm kỹ năng tăng bao nhiêu;
- thêm được bao nhiêu tin "khớp" (đáp ứng từ 70% kỹ năng);
- một ý tưởng dự án để luyện (viết sẵn theo nhóm kỹ năng).

Danh sách xếp theo **số tin yêu cầu**, không theo mức tăng điểm.

### 3.6 Quyền riêng tư

Server không lưu CV. Tệp nằm trong RAM; trình duyệt chỉ giữ thông tin tóm tắt của các mục CV để gửi lại khi phân tích.

## 4. Mô hình dự đoán lương

- **Bài toán:** hồi quy, dự đoán lương trung điểm (triệu VND/tháng). Học trên thang `log(1 + lương)`.
- **Đặc trưng:** kỹ năng (0/1), nhóm vị trí, thành phố, cấp bậc (one-hot), số năm kinh nghiệm (chuẩn hóa), từ đơn và cặp từ trong chức danh.
- **Chia dữ liệu:** 4.705 train, 1.177 test, seed 42; so sánh mô hình bằng cross-validation 5-fold lặp 3 lần.
- **Mô hình trên web:** Random Forest (300 cây, `min_samples_leaf = 3`), huấn luyện trên cả 5.882 tin, có dùng từ trong chức danh.
- **Khoảng tham khảo (80%):** lấy phân vị 10% và 90% của `lương thật / lương dự đoán out-of-fold`, rồi nhân với dự đoán.

Kết quả trên tập test, có từ trong chức danh (`analysis/results/test_title.csv`):

| Mô hình | MAE (triệu) | RMSE (triệu) | R² |
| --- | --- | --- | --- |
| Đoán trung vị (baseline) | 7,74 | 12,25 | -0,08 |
| Hồi quy tuyến tính | 5,82 | 10,28 | 0,24 |
| Ridge | 5,29 | 9,21 | 0,39 |
| Lasso | 5,34 | 9,28 | 0,38 |
| Random Forest | 5,21 | 8,96 | 0,43 |
| Gradient Boosting | 5,20 | 9,06 | 0,41 |

Thêm dần đặc trưng (Random Forest, MAE cross-validation trên tập train): chỉ kinh nghiệm 7,04 → thêm nhóm vị trí 6,15 → kỹ năng 5,75 → thành phố và cấp bậc 5,28 → chức danh 4,92.

Streamlit còn dùng hệ số Lasso để ước lượng mức chênh lương đi kèm từng kỹ năng. Đây là tương quan, không phải nhân quả.

## 5. Hạn chế

- So kỹ năng theo đúng tên sau chuẩn hóa, không hiểu nghĩa (không biết hai công nghệ gần nhau).
- Kỹ năng ngoài từ vựng hoặc ngoài danh sách từ khóa thì không được tính.
- Điểm kinh nghiệm khá gắt với sinh viên vì so với mọi cấp bậc trong nhóm.
- Các trọng số 50/25/25 và 70/20/10 do nhóm tự đặt, chưa kiểm định với dữ liệu tuyển dụng thật.
- Điểm CV đo mức phù hợp với tin đã thu thập, không phải khả năng trúng tuyển.
- Dữ liệu chủ yếu từ TiniX, là dữ liệu lịch sử, nhiều tin không công bố lương.
- R² khoảng 0,43: phần lớn chênh lệch lương vẫn chưa được giải thích, nên chỉ xem là ước lượng tham khảo.

## 6. Hướng có thể dùng LLM sau này (chưa làm)

- Đọc CV có bố cục lạ, PDF scan.
- Nhận xét chất lượng cách viết thành tích.
- So kỹ năng theo ngữ nghĩa bằng embedding.

Nếu làm, cần tính đến chi phí, việc gửi CV ra dịch vụ ngoài và khả năng model bịa nội dung.
