# 7. Phân tích thị trường tuyển dụng ngành IT

Tool Python thu thập tin IT đang mở tại Việt Nam. Dữ liệu từ các nguồn được đưa về một cấu trúc CSV, giữ tên nguồn và liên kết gốc của từng tin.

- [CSV dữ liệu đã trích xuất](data/job-features.csv)
- [Báo cáo phân tích thị trường tuyển dụng IT](BAO_CAO_PHAN_TICH.md)

## Mở giao diện theo dõi

Cần Python 3.10 trở lên và kết nối Internet. Mọi thư viện dùng trong tool đều có sẵn trong Python.

```bash
python3 -m it_market dashboard
```

Mở [giao diện trên máy bạn](http://127.0.0.1:8765). Chọn các nguồn, nhập bộ lọc nếu cần và bấm **Bắt đầu cào**. Giao diện cập nhật khoảng mỗi giây với số tin, trạng thái từng nguồn và nhật ký. Nút **Dừng** cho tool xử lý xong yêu cầu mạng đang gửi rồi kết thúc lượt cào. Nếu đã thu được tin, có thể tải CSV ngay sau khi dừng. Tệp của từng lượt được lưu trong `data/runs/`.

## Chạy từ terminal

```bash
# Chạy tất cả nguồn đã cấu hình
python3 -m it_market --source all --city hcm --pages 2 --output data/jobs.csv

# Chọn từng nguồn nếu cần
python3 -m it_market --source opswat --source kms --query developer --days 30

# Quét nguồn hiện tại trước, sau đó dùng VietJobs để đủ 1.000 tin
python3 -m it_market --source all --source vietjobs --pages 9 --target 1000 --output data/jobs-1000.csv

# Xuất toàn bộ tin đã lưu từ các lượt quét
python3 -m it_market export --output data/jobs-current.csv

# Cách gọi chỉ dùng TechJobs.vn
python3 -m it_market --query developer --pages 3
```

Lệnh không có `--source` xuất `data/techjobs.csv`. Lệnh có `--source` mặc định xuất `data/jobs.csv` và hiển thị tiến độ trong terminal. Giao diện theo dõi những lượt được khởi chạy từ giao diện. `--pages` áp dụng cho từng nguồn. Với nguồn đọc qua Gemini, mỗi trang cho phép gửi thêm tối đa 10 URL cần đọc hoặc kiểm tra lại. Kết quả còn hạn trong danh sách hiện tại vẫn được đưa vào CSV nếu khớp bộ lọc.

Tool lưu tin đã xử lý trong `data/crawl.sqlite3`. Dashboard hiển thị số **mới**, **đã có**, **bị lọc**, **không đọc được** và lý do dừng của từng nguồn. Tin mới là ID lần đầu được lưu thành công theo nguồn kể từ khi có cơ sở dữ liệu. Mỗi CSV vẫn chứa cả tin mới và tin đã có phù hợp trong lượt đó. CSV cũ không được nhập tự động vào SQLite.

## Nguồn dữ liệu

| Nguồn | Cách kết nối |
| --- | --- |
| TechJobs.vn | REST API và công cụ `get_job`. Khách đọc tối đa 3 trang, mỗi trang 10 tin. `TECHJOBS_API_KEY` cho phép tối đa 50 tin mỗi trang. [Tài liệu TechJobs.vn](https://techjobs.vn/developers) · [Chi tiết tin](https://techjobs.vn/SKILL.md) |
| OPSWAT, Axon | Greenhouse Job Board API, lọc tin có địa điểm Việt Nam. [Tài liệu Greenhouse](https://docs.greenhouse.io/job-board.html) |
| KMS Technology, Bosch Group, Grab, Gameloft, Carousell Group, Endava, Renesas Electronics | SmartRecruiters Posting API với `country=vn`. Mỗi trang đọc 25 tin ở Bosch và Grab, 10 tin ở các nguồn còn lại trước khi lọc vị trí IT. [Tài liệu SmartRecruiters](https://developers.smartrecruiters.com/docs/posting-api) |
| Keyloop, Amanotes, Gradion | Lever Postings API, tối đa 25 tin mỗi trang trước khi lọc địa điểm và vị trí IT. API này không công bố ngày đăng. [Tài liệu Lever](https://github.com/lever/postings-api) |
| TopCV | Feed được cấp quyền qua `TOPCV_FEED_URL` hoặc đọc URL chi tiết bằng Gemini. [Điều khoản TopCV](https://www.topcv.vn/terms-of-service) |
| VietnamWorks | Feed được cấp quyền qua `VIETNAMWORKS_FEED_URL` hoặc đọc URL chi tiết bằng Gemini. |
| VietJobs | Dữ liệu lịch sử tháng 7–10/2025. Chọn riêng trên dashboard hoặc dùng `--source vietjobs`. [Bộ dữ liệu](https://huggingface.co/datasets/dinhieufam/VietJobs/blob/ea14051/VietJobs.csv) · [Bài báo VietJobs của Pham Dinh, Nguyen Huy và El-Haj](https://arxiv.org/abs/2603.05262) |

Ô **Dừng khi đủ số tin** trên dashboard và `--target` trong terminal đặt giới hạn tổng số dòng duy nhất của lượt quét. Nếu hết nguồn trước khi đạt mục tiêu, tool vẫn xuất phần thu được. VietJobs được lọc theo quốc gia và chức danh IT, loại các bản ghi có cùng chức danh, địa điểm, mô tả và yêu cầu sau chuẩn hóa. CSV lịch sử để trống công ty, URL gốc và ngày đăng vì các trường đó không có trong bản phát hành. Bộ lọc theo số ngày bỏ qua nguồn lịch sử này.

### Đọc tin bằng Gemini

Các nguồn URL hỗ trợ là feed HTTPS được cấp quyền và tệp `data/topcv-urls.txt` hoặc `data/vietnamworks-urls.txt` chứa URL tin được phép sử dụng. Tệp nhận mỗi dòng một URL chi tiết. Khi có feed, tool ưu tiên feed và lấy lại danh sách từ feed mỗi lượt. Tool kiểm tra domain, mẫu trang chi tiết và ID trước khi gọi Gemini.

Đặt `GEMINI_API_KEY` trong môi trường, hoặc đặt `GEMINI_ENV_FILE` trỏ tới tệp `.env` có dòng `GEMINI_API_KEY=...`. Tool đọc key khi bắt đầu quét và gửi key qua header đến API của Google.

```bash
# Mở dashboard với cấu hình Gemini đã có
GEMINI_ENV_FILE=/duong/dan/toi/.env python3 -m it_market dashboard

# Hoặc chạy hai nguồn Gemini từ terminal
GEMINI_ENV_FILE=/duong/dan/toi/.env python3 -m it_market --source topcv --source vietnamworks --pages 1
```

Tool mặc định dùng `gemini-2.5-flash-lite` với thinking tắt, gộp tối đa 5 link mỗi yêu cầu và báo số token từ API trong nhật ký. Nếu model mặc định không khả dụng, tool có thể chuyển sang `gemini-3.1-flash-lite`. Tool giữ kết quả đọc thành công trong 7 ngày và đợi 24 giờ trước khi gửi lại URL mà Gemini không đọc được hoặc không trả về tin. URL chưa đọc được ưu tiên trước URL đến hạn kiểm tra lại. Mỗi lượt áp dụng bộ lọc hiện tại cả với kết quả lấy từ SQLite. [Gemini URL Context](https://ai.google.dev/gemini-api/docs/url-context)

### Dùng feed được cấp quyền

Khi có feed TopCV hoặc VietnamWorks được phép dùng, đặt `TOPCV_FEED_URL` hoặc `VIETNAMWORKS_FEED_URL` trước khi khởi động. Có thể đặt `TOPCV_FEED_TOKEN` hoặc `VIETNAMWORKS_FEED_TOKEN` nếu feed yêu cầu Bearer token. Nếu feed chỉ cung cấp link, dùng JSON `{"urls": ["https://..."]}` với URL chi tiết đúng nguồn và cấu hình Gemini. Feed cung cấp đủ trường dùng cấu trúc bên dưới và được đọc trực tiếp.

```json
{
  "jobs": [
    {
      "id": "example-id",
      "url": "https://www.topcv.vn/viec-lam/duong-dan-tin",
      "title": "Backend Developer",
      "company": "Tên công ty",
      "location": "Hà Nội",
      "skills": ["Python", "PostgreSQL"],
      "years_of_experience": "3+",
      "salary": {"min": 20000000, "max": 35000000, "currency": "VND", "period": "month"},
      "posted_at": "2026-11-18T02:00:00Z"
    }
  ]
}
```

`id`, `url` và `title` là các trường bắt buộc trong mỗi tin. Bộ lọc ấn định địa điểm hoặc thời gian đăng chỉ giữ các tin có thông tin tương ứng. Khi một nguồn gặp lỗi, tool tiếp tục chạy những nguồn còn lại và xuất phần dữ liệu đã thu được. Các bản trùng ID trong cùng một nguồn được bỏ qua.

## Dữ liệu đầu ra

Chạy `python3 -m it_market export --features` để tạo `data/job-features.csv` từ kho SQLite. File giữ chức danh và địa điểm, các khoảng lương và kinh nghiệm, danh sách kỹ năng và nguồn tin. Nếu có bản VietJobs gốc trên máy, tool giữ thêm quốc gia và lương nguyên văn, đồng thời dò từ khóa kỹ năng trong yêu cầu hoặc mô tả khi trường kỹ năng bị thiếu. Cột `skills_basis` cho biết cách lấy kỹ năng. Dòng VietJobs chưa phân loại được giữ trống `role`.

| Cột | Nội dung |
| --- | --- |
| `job_id`, `source`, `source_url` | ID, nguồn, liên kết về tin trên TechJobs.vn |
| `title`, `role`, `company`, `location`, `city` | Chức danh gốc, nhóm vị trí suy ra từ chức danh, công ty và địa điểm |
| `seniority`, `employment_type`, `workplace_type` | Cấp bậc, loại hợp đồng và hình thức làm việc nếu nguồn cung cấp |
| `skills`, `nice_to_have_skills` | Mảng JSON chứa kỹ năng chính và kỹ năng ưu tiên, đã chuẩn hóa một số tên như `reactjs` → `react` |
| `experience_raw`, `experience_years_min`, `experience_years_max` | Kinh nghiệm theo nguồn và khoảng năm chuẩn hóa. Ví dụ `3+` có cận dưới bằng 3 và cận trên trống |
| `salary_min`, `salary_max`, `salary_currency`, `salary_period` | Mức lương công bố, đồng tiền và kỳ trả lương theo nguồn |
| `salary_min_vnd_month`, `salary_max_vnd_month` | Lương VND theo tháng. Lương VND theo năm được chia cho 12 |
| `posted_at`, `collected_at` | Ngày đăng theo nguồn và thời điểm thu thập theo UTC |

Ô trống biểu thị trường thiếu hoặc giá trị chưa chuẩn hóa được. `seniority` được giữ riêng với số năm kinh nghiệm. Với OPSWAT và KMS Technology, tool dò kỹ năng và kinh nghiệm trong phần mô tả tuyển dụng. Lương từ mô tả chỉ được ghi khi nhận diện được số tiền cùng đơn vị kỳ trả. Mẫu thu được phụ thuộc vào nguồn, truy vấn và số trang đã lấy. Điều khoản TechJobs.vn yêu cầu thỏa thuận trước khi dùng dịch vụ để huấn luyện mô hình. [Điều khoản TechJobs.vn](https://techjobs.vn/terms)
