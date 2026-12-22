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

Trọng số là đề xuất ban đầu, sẽ chỉnh sau khi thử trên CV thật. Trang kết quả hiện điểm từng phần.

## Bước 4. Gợi ý job

- [ ] Xếp hạng tin theo kỹ năng, vị trí, kinh nghiệm và thành phố.
- [ ] Mỗi gợi ý ghi rõ phần khớp và phần thiếu.
- [ ] Dữ liệu lịch sử ghi là "tin tương tự". Chỉ ghi "đang tuyển" khi đã crawl mới và kiểm tra tin còn mở.

## Bước 5. Gợi ý sửa CV

Gợi ý chia làm hai nhóm:

**Sửa được ngay**

- [ ] Kỹ năng có nhắc trong mô tả dự án nhưng thiếu ở mục kỹ năng.
- [ ] Cách viết chưa phổ biến (ví dụ "k8s" thì ghi thêm "Kubernetes").
- [ ] Thiếu mục, thiếu link, mô tả chưa nêu kết quả. Đưa mẫu câu có chỗ trống để người dùng tự điền số liệu thật.

**Cần học hoặc làm thêm**

- [ ] Kỹ năng còn thiếu, xếp theo số tin yêu cầu.
- [ ] Gợi ý một dự án nhỏ để luyện từng nhóm kỹ năng.

Với mỗi gợi ý:

- [ ] Hiện mức điểm tăng và số tin khớp thêm nếu áp dụng, tính bằng cách chấm lại hồ sơ giả định.
- [ ] Ghi rõ kỹ năng chỉ nên thêm vào CV khi người dùng thật sự có.
- [ ] Không cộng thêm điểm khi lặp lại từ khóa.

## Bước 6. API và giao diện

- [ ] Thêm `POST /api/phan-tich`, nhận hồ sơ đã xác nhận cùng thông tin các mục CV.
- [ ] Trang kết quả: điểm, lương ước lượng, kỹ năng thiếu, job, gợi ý sửa.
- [ ] Cho đánh dấu kỹ năng đang có hoặc tải bản CV mới để so điểm trước và sau.
- [ ] Giữ nguyên nguyên tắc không lưu CV.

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
