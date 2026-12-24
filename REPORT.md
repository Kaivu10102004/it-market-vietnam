# REPORT: Thuật toán và mô hình trong IT Market

Tài liệu mô tả đúng theo mã nguồn (đã gồm bước 6 của `PLAN_PHAN_TICH_CV.md`).

## 0. Tổng quan

| Phần | Kỹ thuật | Có dùng LLM? | File chính |
| --- | --- | --- | --- |
| Đọc URL TopCV, VietnamWorks, JobsGO, 123job và CareerViet | Gemini với công cụ URL Context | **Có** | `it_market/gemini.py` |
| Cào tin từ API/feed, nhập dữ liệu có sẵn | Regex, từ điển | Không | `it_market/sources.py`, `jd.py`, `extract.py`, `import_*.py` |
| Làm sạch và thống kê tin | Luật chuẩn hóa, đếm tần suất | Không | `analysis/preprocess.py`, `cv_analysis.py` |
| Đọc CV | Regex, từ điển, cosine có trọng số IDF | Không | `analysis/cv_reader.py`, `salary_site/app.py` |
| Chấm CV, gợi ý tin, gợi ý sửa | Công thức điểm theo luật | Không | `cv_score.py`, `cv_jobs.py`, `cv_advice.py` |
| Dự đoán lương | Stacking mặc định, Random Forest và Voting để đối chiếu | Không | `analysis/model.py`, `analysis/benchmark.py` |

Khi người dùng phân tích CV, không có LLM hay API ngoài nào được gọi. Kết quả lặp lại được (riêng số năm tính từ mốc "hiện tại" thay đổi theo ngày) và giải thích được bằng công thức.

## 1. LLM: đọc tin bằng Gemini

Khi có khóa, Gemini là bộ đọc ưu tiên cho các URL chi tiết trên website. Với JobsGO, CareerViet và 123job, `crawl_boards.py` kiểm tra robots.txt, lọc URL và gọi Gemini từng tin sau khi tải trang thành công. Bộ đọc HTML dự phòng dùng JobPosting hoặc dữ liệu nhúng. Cờ `--html-only` tắt Gemini. TopCV và VietnamWorks nhận danh sách URL hoặc feed liên kết. API có đủ dữ liệu và CSV lịch sử được đọc trực tiếp.

Trong mẫu tháng 11/2026, Gemini đã đọc 4 tin TopCV và 5 tin VietnamWorks. Chỉ tin TopCV 2347507 đủ điều kiện lương. Cấu hình mở rộng không thay đổi nguồn của 16 tin HTML, 211 tin API hay 10.585 tin lịch sử.

- **Model:** `gemini-2.5-flash-lite` (tắt thinking). Nếu API trả 403 hoặc 404 thì thử `gemini-3.1-flash-lite`. Lỗi hạn mức (429) thì dừng.
- **Đầu vào:** prompt tiếng Việt kèm tối đa 5 URL mỗi yêu cầu, công cụ `urlContext`, `temperature = 0`, `maxOutputTokens = 1200`.
- **Đầu ra:** mảng JSON gồm `id, title, company, location, skills, experience_raw, salary_raw, posted_at`.
- **Kiểm soát đầu ra:** chỉ nhận tin mà metadata xác nhận đã tải đúng URL; prompt yêu cầu bỏ qua chỉ dẫn nằm trong trang; `id` lạ bị loại.
- **Phần không giao cho LLM:** nhóm vị trí, lương và kinh nghiệm được chuẩn hóa lại bằng regex.
- **Cache TopCV và VietnamWorks:** kết quả đọc được lưu trong SQLite để không gửi lại liên tục (xem `README.md`).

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

## 4. Sáu mô hình dự đoán lương ban đầu

- **Bài toán:** hồi quy, dự đoán lương trung điểm (triệu VND/tháng). Học trên thang `log(1 + lương)`.
- **Đặc trưng:** kỹ năng (0/1), nhóm vị trí, thành phố, cấp bậc (one-hot), số năm kinh nghiệm (chuẩn hóa), từ đơn và cặp từ trong chức danh.
- **Chia dữ liệu:** 4.705 train, 1.177 test, seed 42; so sánh mô hình bằng cross-validation 5-fold lặp 3 lần.
- **Mô hình đối chiếu** Random Forest (300 cây, `min_samples_leaf = 3`), huấn luyện trên cả 5.882 tin, có dùng từ trong chức danh.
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
- Với Random Forest, R² khoảng 0,43 nên phần lớn chênh lệch lương vẫn chưa được giải thích, nên chỉ xem là ước lượng tham khảo.

## 6. Hướng có thể dùng LLM sau này (chưa làm)

- Đọc CV có bố cục lạ, PDF scan.
- Nhận xét chất lượng cách viết thành tích.
- So kỹ năng theo ngữ nghĩa bằng embedding.

Nếu làm, cần tính đến chi phí, việc gửi CV ra dịch vụ ngoài và khả năng model bịa nội dung.

## 7. Thử nghiệm và kiểm thử phần mềm ngày 23/12/2026

### 7.1 Hồ sơ Junior Full Stack tại Hà Nội

Với tệp `cv_test/CV_Mẫu_IT_Junior_Fullstack.pdf`, API `/api/cv` nhận diện 28 kỹ năng trong `all_skills`. Trong đó, 26 kỹ năng thuộc từ vựng của mô hình lương. API trả về `years = null`, nên nhóm nhập giả định **một năm kinh nghiệm** rồi gửi đầy đủ 28 kỹ năng cùng thông tin các mục CV tới `/api/phan-tich`.

| Kết quả | Giá trị | Cách diễn giải |
| --- | ---: | --- |
| Kỹ năng | 46/50 | Tính trên nhóm khớp nhất trong 396 tin có ít nhất ba kỹ năng |
| Kinh nghiệm | 3/25 | Đáp ứng 11,9% trong 370 tin có yêu cầu về số năm |
| Trình bày | 21/25 | Hệ thống chưa nhận diện dòng thành tích có số liệu |
| Tổng điểm | 70/100 | Điểm để đối chiếu các bản CV trong cùng nhóm vị trí |
| Lương ước lượng | 21 triệu đồng/tháng | Khoảng tham khảo từ 13,9 đến 32,5 triệu đồng/tháng |

Ứng dụng trả về năm tin tương tự trong dữ liệu lịch sử. Trong nhóm Full Stack có 143 tin yêu cầu Java. Khi mô phỏng việc bổ sung Java, điểm kỹ năng tăng 1,3 và có thêm 34 tin đạt ngưỡng đáp ứng 70% kỹ năng. Kết quả này giúp ứng viên chọn kỹ năng để học. Chỉ nên ghi Java vào CV khi đã có kỹ năng đó.

### 7.2 Kết quả kiểm thử tự động

Cả **105/105 ca kiểm thử** đều đạt. Bộ kiểm thử gồm kiểm thử đơn vị và tích hợp. Các ca kiểm thử bao gồm đọc CV và chấm điểm, kiểm tra đầu vào API, dự đoán bằng Random Forest thu gọn trên dữ liệu giả lập, nhập và lọc tin trùng, quản lý lượt thu thập, lưu SQLite và xuất CSV. Các ca gọi mạng dùng phản hồi mô phỏng.

| Phạm vi đo | Đã chạy | Tổng số | Tỷ lệ |
| --- | ---: | ---: | ---: |
| Câu lệnh Python | 2.247 | 3.168 | 70,93% |
| Nhánh | 667 | 1.002 | 66,57% |
| Toàn dự án Python | 2.914 | 4.170 | **69,88%** |
| Riêng năm tệp `analysis/cv_*.py` | 370 | 375 | 98,67% |
| Riêng `salary_site/` | 252 | 257 | 98,05% |
| Riêng `it_market/` | 1.988 | 2.900 | 68,55% |

Ba dòng cuối là các tập con. Cấu hình `.coveragerc` tính cả các tệp Python chưa được gọi trong `analysis/`, `salary_site/` và `it_market/`. Với cùng phạm vi đo, 19 ca ban đầu đạt 16,81%, 85 ca đạt 58,06% và 105 ca đạt 69,88%. Đây là mức bao phủ mã trong lần chạy, không cho biết tỷ lệ dự đoán lương đúng hay tỷ lệ đọc đúng CV.

### 7.3 Cách đo lại

Trong môi trường ảo của dự án, chạy từ thư mục gốc với Python 3.11 trở lên.

```sh
python -m pip install -r requirements-test.txt
python -m coverage run -m unittest discover -s tests
python -m coverage report
python -m coverage html
python -m coverage json
```

Báo cáo HTML tại `htmlcov/index.html` cho biết từng dòng và nhánh chưa chạy. Tệp `coverage.json` chứa các số đếm để tính lại bảng trên. Giao diện Streamlit chưa có ca kiểm thử và JavaScript nằm ngoài phạm vi đo. Bước tiếp theo là kiểm tra luồng trên trình duyệt, đối chiếu 10–20 CV ẩn danh với người đọc và đánh giá mô hình lương trên 665 tin giữ riêng. Mục 8 trình bày kết quả đánh giá lương ngày 24/12.

## 8. Thí nghiệm mở rộng ngày 24/12/2026

### 8.1 Chọn mô hình

Nhóm so sánh 16 cấu hình dự đoán trung điểm khoảng lương đăng tuyển. Nhóm dùng 4.705 tin để huấn luyện và chọn mô hình theo MAE trung bình qua 5 phần kiểm định chéo, lặp 3 lần với hạt giống 42. Tập kiểm tra gồm 1.177 tin. Để đánh giá khả năng dự đoán cho doanh nghiệp mới, nhóm chạy thêm GroupKFold với 5 phần trên 4.363 tin có tên công ty, loại 342 tin thiếu tên khỏi phép đo này. Các tin cùng tên công ty sau chuẩn hóa luôn thuộc cùng một phần.

Nhóm huấn luyện trên thang log1p và tính sai số sau khi đổi về triệu đồng/tháng. Mỗi lần chia dữ liệu, nhóm xây dựng từ vựng chức danh trên phần huấn luyện. Optuna thử 20 cấu hình LightGBM trên tập huấn luyện. Do dùng lại tập này để kiểm định chéo, kết quả kiểm định của cấu hình đã tinh chỉnh có thể lạc quan.

| Cấu hình | MAE kiểm định | MAE theo công ty | MAE kiểm tra | RMSE kiểm tra | R² kiểm tra |
|---|---:|---:|---:|---:|---:|
| Voting | 4,816 | 4,812 | 5,086 | 8,842 | 0,440 |
| LightGBM + Optuna | 4,841 | 4,852 | 5,136 | 8,808 | 0,444 |
| CatBoost | 4,857 | 4,843 | 5,098 | 8,875 | 0,436 |
| XGBoost | 4,872 | 4,880 | 5,095 | 8,841 | 0,440 |
| LightGBM | 4,888 | 4,932 | 5,172 | 8,865 | 0,437 |
| Random Forest | 4,924 | 5,013 | 5,206 | 8,956 | 0,426 |
| Stacking | 4,943 | 4,948 | 5,160 | 8,643 | 0,465 |
| Ridge | 4,953 | 4,893 | 5,290 | 9,211 | 0,392 |
| SVR | 4,967 | 5,007 | 5,144 | 8,845 | 0,440 |
| Gradient Boosting | 4,972 | 4,898 | 5,204 | 9,061 | 0,412 |
| Ridge + TF-IDF | 4,988 | 4,920 | 5,309 | 9,248 | 0,387 |
| Lasso | 4,990 | 4,896 | 5,343 | 9,282 | 0,383 |
| Extra Trees | 5,009 | 5,131 | 5,228 | 8,931 | 0,429 |
| MLP | 5,415 | 5,439 | 5,511 | 9,586 | 0,342 |
| Hồi quy tuyến tính | 5,646 | 5,684 | 5,824 | 10,282 | 0,243 |
| Baseline (luôn đoán trung vị) | 7,528 | 7,344 | 7,745 | 12,252 | -0,075 |

Voting kết hợp CatBoost (35%), XGBoost (25%), LightGBM (25%) và Ridge với TF-IDF (15%). Stacking dùng cùng bốn mô hình cơ sở. Nhóm chia dữ liệu huấn luyện thành ba phần, lần lượt học từ hai phần và dự đoán phần còn lại. Với mỗi tin, bốn dự đoán ngoài mẫu trở thành đầu vào cho hồi quy Ridge ở tầng thứ hai. Ridge học các hệ số không âm và hệ số chặn với mức điều chuẩn α = 10. Khi triển khai, bốn mô hình cơ sở học lại trên cả 5.882 tin. Ridge kết hợp dự đoán của chúng cho từng hồ sơ mới. Voting đạt MAE kiểm định thấp nhất và giảm MAE 2,31% so với Random Forest trên 1.177 tin. Stacking đạt RMSE thấp nhất trên tập kiểm tra.

### 8.2 Đối chiếu bổ sung trên 665 tin giữ riêng

Sau khi chọn Voting, nhóm huấn luyện lại Voting và Random Forest trên cả 5.882 tin. Không có cặp nguồn và mã tin nào trùng giữa hai tập. TiniX đóng góp 659 trong 665 tin nên kết quả ít phản ánh các nguồn tuyển dụng khác.

| Mô hình | MAE | RMSE | R² |
|---|---:|---:|---:|
| Random Forest | 5,226 | 8,779 | 0,439 |
| Voting | 5,130 | 8,348 | 0,492 |
| Stacking | 5,246 | 8,195 | 0,511 |

So với Random Forest, MAE của Voting giảm 1,84%, tương ứng khoảng 96.000 đồng/tháng. Nhóm lấy mẫu lại theo 577 công ty trong 5.000 lần, giữ cặp sai số của hai mô hình trên từng tin. Khoảng tin cậy 95% cho MAE của Voting trừ MAE của Random Forest là [−0,252, +0,063] triệu đồng/tháng. Khoảng này chứa 0 nên chưa thể khẳng định Voting giảm MAE ổn định.

**Website chọn Stacking làm mặc định** vì nhóm ưu tiên RMSE để hạn chế các sai số lớn. Nhóm đưa ra quyết định sau khi xem kết quả kiểm tra và đánh giá Voting nên kết quả của Stacking trên 665 tin là phép đối chiếu bổ sung. Stacking giảm RMSE 6,66% so với Random Forest và đạt R² trên 0,50. MAE vẫn cao hơn Voting khoảng 116.000 đồng/tháng. Trên tập 1.177 tin, Stacking dự đoán thấp ở 71 trong 76 tin có trung điểm lương từ 40 triệu đồng/tháng. Các lần tinh chỉnh tiếp theo cần tập đánh giá mới.

### 8.3 Khoảng dự đoán và giải thích kết quả

Với Stacking, nhóm lấy dự đoán nhân với 0,628 và 1,420 để tạo khoảng lương. Khoảng này bao phủ 518/665 tin (77,89%) và rộng trung bình 14,16 triệu đồng/tháng. Với Voting, nhóm dùng tỷ lệ giữa lương đăng tuyển và dự đoán ngoài mẫu để lập khoảng lương. Khoảng này chứa trung điểm lương của 519/665 tin (78,05%), rộng trung bình 14,15 triệu đồng/tháng. LightGBM dự đoán trực tiếp phân vị 10% và 90%, bao phủ 495/665 tin (74,44%) với độ rộng trung bình 13,48 triệu đồng/tháng. Cả ba phương pháp đều chưa đạt mục tiêu 80%.

Nhóm dùng SHAP cho riêng LightGBM đã tinh chỉnh trên 256 tin lấy ngẫu nhiên từ tập kiểm tra. Các đặc trưng có đóng góp tuyệt đối trung bình lớn trên thang log gồm từ “vien” trong chức danh, cấp thực tập và số năm kinh nghiệm tối thiểu. Kết quả này chỉ giải thích dự đoán của LightGBM.

### 8.4 Kiểm thử và tái lập

Cả 125 ca đều đạt khi cài đủ thư viện mở rộng. Coverage Python đạt 71,86% với 2.542/3.480 câu lệnh và 742/1.090 nhánh. Riêng `analysis/benchmark.py` đạt 93,62%. Phép đo chưa bao gồm JavaScript.

Xem [hướng dẫn chạy](QUICKSTART.md) và [bảng kết quả gốc](analysis/results/extended/). Sau khi kích hoạt môi trường và cài các thư viện, dùng `./analysis/run_extended.sh test` để kiểm thử, `python -m coverage html` để xuất báo cáo và `./analysis/run_extended.sh web` để mở web có Voting.
