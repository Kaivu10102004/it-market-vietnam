# Plan: Phân tích CV, chấm điểm, gợi ý job và gợi ý sửa CV

## Mục tiêu

Người dùng tải một CV lên và nhận được: điểm phù hợp với thị trường, lương ước lượng, kỹ năng còn thiếu, tin tuyển dụng phù hợp và cách sửa CV để đáp ứng nhiều yêu cầu hơn.

Luồng: tải CV → đọc và cho sửa hồ sơ → phân tích → trang kết quả → sửa CV và chấm lại.

Phần này mở rộng `salary_site/`, dùng lại chức năng đọc CV PDF/DOCX/TXT và mô hình lương đang có. Bản đầu không dùng LLM.

## Bước 1. Đọc CV tốt hơn

- [x] Tính số năm kinh nghiệm từ các mốc như "03/2023 – nay", không tính thời gian học và không đếm trùng.
- [x] Đoán top 3 nhóm vị trí từ cả chức danh và bộ kỹ năng.
- [x] Nhận diện các mục: liên hệ, học vấn, kinh nghiệm, dự án, kỹ năng.
- [x] Dùng bộ từ vựng kỹ năng từ toàn bộ tin IT có kỹ năng cho phần phân tích. Mô hình lương giữ từ vựng riêng.

Xong bước 1. M đứng ở thư mục gốc dự án (chỗ có README.md) rồi chạy:

Git có thể cảnh báo "trailing whitespace" do file dùng xuống dòng kiểu Windows (CRLF), m bỏ qua được.

Đã làm

Số năm kinh nghiệm giờ tính được từ mốc kiểu 03/2024 - Present, gộp các khoảng chồng nhau và bỏ mục học vấn, dự án. Nếu CV tự ghi "N năm kinh nghiệm" thì ưu tiên số đó.
Web gợi ý top 3 nhóm vị trí dựa trên bộ kỹ năng.
CV được dò bằng bộ từ vựng kỹ năng rộng hơn. Mô hình lương giữ nguyên.
Các từ dễ nhầm như go, r, api chỉ được nhận khi nằm trong mục kỹ năng.

Kết quả test

5 unit test đều pass, patch áp sạch lên bản zip m gửi, và luồng đọc CV → ước lượng lương chạy được với một CV mẫu t tự viết.
Trên 235 tin holdout (lấy kỹ năng của tin giả làm CV), vị trí đúng nằm trong top 3 ở 84% số tin, đứng đầu ở 55%. Nếu luôn đoán 3 nhóm phổ biến nhất thì top 3 chỉ đạt 54%.

## Bước 2. Phân tích thị trường theo vị trí

File mới: `analysis/cv_analysis.py`

- [x] Top kỹ năng được yêu cầu theo vị trí.
- [x] Kỹ năng đã có và còn thiếu.
- [x] Phân bố lương và kinh nghiệm yêu cầu, kèm số tin làm mẫu.

Xong bước 2. M áp tiếp lên bản đã có patch bước 1:

Với một vị trí và bộ kỹ năng, nó trả về top 15 kỹ năng được yêu cầu (đánh dấu cái đã có), kỹ năng còn thiếu, độ phủ, lương và kinh nghiệm yêu cầu kèm số tin làm mẫu. 7 test đều pass. Phần này chưa hiện lên web, việc đó nằm ở bước 6.

Có một vấn đề cần xử lý trước khi chấm điểm. Hồ sơ Java Backend trong ví dụ, khá đầy đủ, chỉ đạt độ phủ 38%. Lý do là nhóm "Backend" gộp chung nhiều hướng, nên nó bị tính là thiếu cả node.js lẫn python, dù ít tin nào đòi biết hết cùng lúc. Nếu dùng thẳng con số này thì điểm sẽ thấp oan, và gợi ý sửa CV sẽ bảo người ta học đủ mọi ngôn ngữ.

Ở bước 3 t đề xuất chấm theo từng tin: xét mỗi tin Backend xem CV đáp ứng bao nhiêu phần trăm yêu cầu của tin đó, rồi lấy trung bình nhóm 20% tin khớp nhất. Cách này đúng hơn với người đi theo một hướng cụ thể, và dùng lại được cho phần gợi ý job ở bước 4. M đồng ý thì t làm theo hướng này.

## Bước 3. Chấm điểm CV (thang 100)

| Thành phần | Điểm | Cách tính |
| --- | --- | --- |
| Kỹ năng | 50 | Độ phủ kỹ năng của vị trí mục tiêu, có trọng số theo tần suất |
| Kinh nghiệm | 25 | So với yêu cầu trong các tin cùng vị trí |
| Trình bày | 25 | Đủ các mục, có link GitHub/portfolio, thành tích có số liệu |

- [x] `analysis/cv_score.py`: kỹ năng chấm theo từng tin (tin có từ 3 kỹ năng, trung bình nhóm 20% khớp nhất), kinh nghiệm, trình bày.

Trọng số là đề xuất ban đầu, sẽ chỉnh sau khi thử trên CV thật. Trang kết quả hiện điểm từng phần.

Mình đã làm xong bước 3. Bạn áp buoc3-cham-diem.patch ở thư mục gốc, lên bản đã có bước 1 và 2:

sh
git apply buoc3-cham-diem.patch
python -m unittest discover -s tests
python analysis/cv_score.py Backend cv.txt java,mysql,docker 2

Patch áp sạch lên bản zip bạn gửi và 12 test đều pass. Git sẽ cảnh báo "trailing whitespace" do file dùng CRLF, bạn bỏ qua được.

Cách chấm

Kỹ năng (50): chấm theo từng tin như đề xuất ở cuối bước 2, vì mình hiểu "làm tiếp" là bạn đồng ý. Chỉ xét tin ghi từ 3 kỹ năng, để tin có 1 kỹ năng không cho khớp 100% quá dễ, rồi lấy trung bình 20% tin khớp nhất. Trọng số theo tần suất không còn tính riêng, vì kỹ năng phổ biến vốn xuất hiện ở nhiều tin.
Kinh nghiệm (25): 25 × tỷ lệ tin cùng vị trí mà bạn đạt số năm tối thiểu. Không đọc được số năm thì tạm tính 0 điểm.
Trình bày (25): thông tin liên hệ 3, bốn mục CV 13, link GitHub/portfolio 4, số liệu thành tích 4 (đủ 3 dòng thì trọn điểm).

Kết quả thử

Một hồ sơ Java Backend khá đầy đủ (2,8 năm) được 67/100, trong đó độ phủ kỹ năng là 68% (cách cũ với hồ sơ ví dụ ở bước 2 chỉ ra 38%).
Trên 235 tin holdout (lấy kỹ năng của tin làm CV), điểm kỹ năng ở đúng vị trí trung bình là 26,9/50, còn ở các vị trí khác là 15,9/50.

Nên chỉnh trước khi đưa lên web

Điểm kinh nghiệm khá gắt. Hồ sơ 2,8 năm chỉ được 9,4/25 vì đạt yêu cầu của 38% tin Backend. Người 0 năm gần như được 0 điểm. Nếu đối tượng chính là sinh viên, mình đề xuất so với riêng nhóm tin Intern/Fresher/Junior.
Link ẩn trong PDF. Nếu CV chỉ hiện chữ "GitHub" có gắn link, máy có thể không thấy URL và trừ 4 điểm oan.

## Bước 4. Gợi ý job

- [x] Xếp hạng tin theo kỹ năng, vị trí, kinh nghiệm và thành phố.
- [x] Mỗi gợi ý ghi rõ phần khớp và phần thiếu.
- [x] Dữ liệu lịch sử ghi là "tin tương tự". Chỉ ghi "đang tuyển" khi đã crawl mới và kiểm tra tin còn mở.

Mình đã làm xong bước 4. Bạn áp buoc4-goi-y-job.patch (sau hai patch trước) rồi chạy như cũ:

powershell
git apply buoc4-goi-y-job.patch
python analysis/cv_score.py "CV_Mẫu_IT_Junior_Fullstack.pdf" "Full Stack" 1

Số 1 cuối là số năm kinh nghiệm, vì CV mẫu không có ngày thật. 13 test đều pass.

Sau phần điểm sẽ có 5 tin tương tự, mỗi tin ghi kỹ năng khớp và thiếu. Với CV mẫu, đứng đầu là tin Full Stack của VNPT Technology, sau đó có FPT Software và Novaon.

Cách xếp hạng

Chỉ xét tin cùng vị trí có từ 3 kỹ năng: kỹ năng 70 điểm, kinh nghiệm 20, thành phố 10. Tin ghi ít kỹ năng bị giảm nhẹ điểm để không dễ đứng đầu.

Lưu ý

Đây là dữ liệu cũ, nên chỉ coi là "tin tương tự", không phải tin đang tuyển.
Không phải tin nào cũng có link. Link tới huggingface.co chỉ mở trang bộ dữ liệu chứa tin đó, không phải trang ứng tuyển.
CV mẫu liệt kê rất nhiều công nghệ nên các tin đầu đều "Thiếu: không". CV thật sẽ cho thấy phần thiếu rõ hơn.

## Bước 5. Gợi ý sửa CV

Gợi ý chia làm hai nhóm:

**Sửa được ngay**

- [x] Kỹ năng có nhắc trong mô tả dự án nhưng thiếu ở mục kỹ năng.
- [x] Cách viết chưa phổ biến (ví dụ "k8s" thì ghi thêm "Kubernetes").
- [x] Thiếu mục, thiếu link, mô tả chưa nêu kết quả. Đưa mẫu câu có chỗ trống để người dùng tự điền số liệu thật.

**Cần học hoặc làm thêm**

- [x] Kỹ năng còn thiếu, xếp theo số tin yêu cầu.
- [x] Gợi ý một dự án nhỏ để luyện từng nhóm kỹ năng.

Với mỗi gợi ý:

- [x] Hiện mức điểm tăng và số tin khớp thêm nếu áp dụng, tính bằng cách chấm lại hồ sơ giả định.
- [x] Ghi rõ kỹ năng chỉ nên thêm vào CV khi người dùng thật sự có.
- [x] Không cộng thêm điểm khi lặp lại từ khóa.

Đã làm (file `analysis/cv_advice.py`, test `tests/test_cv_advice.py`)

Sửa được ngay: kỹ năng có trong dự án/kinh nghiệm nhưng thiếu ở mục Kỹ năng, cách viết tắt (k8s, js, ts...), thiếu mục hoặc link, thiếu số liệu (kèm mẫu câu để điền).
Cần học thêm: kỹ năng còn thiếu xếp theo số tin yêu cầu, kèm số điểm tăng, số tin khớp thêm (từ 70% kỹ năng của tin) và ý tưởng dự án.

## Bước 6. API và giao diện

- [x] Thêm `POST /api/phan-tich`, nhận hồ sơ đã xác nhận cùng thông tin các mục CV.
- [x] Trang kết quả: điểm, lương ước lượng, kỹ năng thiếu, job, gợi ý sửa.
- [x] Cho đánh dấu kỹ năng đang có hoặc tải bản CV mới để so điểm trước và sau.
- [x] Giữ nguyên nguyên tắc không lưu CV.

Đã làm

`POST /api/phan-tich` trả điểm, lương ước lượng, phân bố lương của nhóm, tin tương tự, gợi ý sửa và kỹ năng nên học. `/api/luong` giữ nguyên.
`/api/cv` trả thêm trường `cv` (có/không từng mục, số dòng có số liệu, kỹ năng chưa đưa vào mục Kỹ năng, chữ viết tắt). Trình duyệt giữ trong bộ nhớ trang và gửi lại, server không cần giữ văn bản CV.
Kết quả hiện ngay dưới phần nhập hồ sơ trên cùng trang. Nút "Phân tích hồ sơ" thay nút ước lượng lương cũ.
Mốc so sánh là lần phân tích đầu; đổi nhóm vị trí thì đặt lại. Khi tải CV mới để so, nhóm vị trí được giữ nguyên.
Nhập tay không tải CV: vẫn có lương, tin và kỹ năng, nhưng không có điểm trình bày và điểm tổng.
Tệp tải lên được giữ trong RAM (trước đây Werkzeug ghi tệp trên 500 KB ra đĩa tạm), phản hồi API đặt `Cache-Control: no-store`.
Test mới: `tests/test_cv_api.py` (dùng mô hình lương giả để chạy nhanh).

## Bước 7. Kiểm thử

- [ ] Thử với 10–20 CV đã xóa thông tin cá nhân.
- [ ] So kỹ năng và số năm máy đọc với kết quả đọc tay.
- [ ] Kiểm tra gợi ý không đề xuất kỹ năng đã có.
- [ ] Kiểm tra luồng ước lượng lương cũ vẫn chạy.

## Để sau

Dùng Gemini viết nhận xét và đề xuất câu chữ. Phải hỏi người dùng trước khi gửi nội dung CV ra ngoài.

## Cần chuẩn bị

- Thư mục `data/` (chưa có trong file zip đã gửi).
- Một số CV mẫu để kiểm thử.
