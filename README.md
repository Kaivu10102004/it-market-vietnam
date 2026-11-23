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

## Nhập thêm tin có lương từ JobsGO và CareerViet

Chuẩn bị CSV UTF-8 từ tin đã đối chiếu hoặc dữ liệu do nguồn cấp. Chỉ nhập
tin IT ở Việt Nam. Dòng đầu cần đủ các cột sau.

```csv
url,title,company,location,salary,experience,skills,posted_at
```

URL trỏ đến tin cụ thể. Lương là khoảng công bố, ví dụ `15 - 20 triệu VNĐ`.
Nếu tin nêu kỳ trả lương khác tháng thì ghi rõ, ví dụ `/năm`. Kinh nghiệm
ghi như trên tin, ví dụ `1 - 2 năm`. Tách kỹ năng bằng `|` và dùng
`YYYY-MM-DD` cho ngày đăng. Có thể để trống kỹ năng và ngày đăng khi nguồn
thiếu. Dùng ngày đăng, thay vì ngày cập nhật hoặc hạn ứng tuyển.

```sh
python3 -m it_market.import_board_jobs da-doi-chieu.csv --output-dir data/import-preview
```

Lệnh kiểm tra URL, chuẩn hóa lương và kinh nghiệm, rồi loại các tin đã có
trong cả hai bộ. Mỗi nguồn có ít nhất hai tin hợp lệ sẽ giữ khoảng 20%,
tối thiểu một tin, cho đánh giá riêng. Thư mục đầu ra gồm bản CSV phân tích
đã ghép và `job-board-holdout.csv`. Sau khi đọc thống kê, thay cả hai tệp
tương ứng trong `data/` bằng kết quả đã duyệt. Giữ tệp đánh giá ngoài
`job-features.csv` để mô hình ứng dụng không dùng nó khi huấn luyện.

### Thu thập bằng dòng lệnh

```sh
python3 -m it_market.crawl_boards \
  https://jobsgo.vn/viec-lam-software-tester.html \
  --limit 30 --salary-only --output data/jobsgo-reviewed.csv
```

Nếu đã được CareerViet cho phép thu thập tự động, chạy cùng lệnh với URL
CareerViet và thêm `--authorized-careerviet`. Có thể truyền các URL tin
cụ thể hoặc URL danh sách. Công cụ tìm liên kết trên các trang danh sách
đã truyền và đọc tối đa số trang chi tiết do `--limit` đặt cho mỗi nguồn.
Công cụ đọc robots.txt, chờ ít nhất một giây giữa các yêu cầu chi tiết
và dừng nguồn khi gặp HTTP 401, 403 hoặc 429.

Để đọc tin từ HTML đã lưu trên máy, truyền `--saved URL đường-dẫn.html`.
Có thể lặp nhiều lần. Chế độ này đọc tệp tại chỗ và giữ URL gốc trong CSV.
Công cụ ưu tiên dữ liệu JobPosting của trang và dùng trường hiển thị cho
lương, kinh nghiệm khi cần. Bật `--salary-only` để chỉ xuất các tin đủ điều
kiện của bước nhập mẫu lương. Đọc lại CSV trước khi chạy
`it_market.import_board_jobs` để ghép vào dữ liệu của đồ án.

### Đọc nhiều trang JobsGO

```sh
python3 -m it_market.crawl_boards \
  https://jobsgo.vn/viec-lam-cong-nghe-thong-tin.html \
  --pages 3 --limit 45 --salary-only \
  --skip-known data/job-features.csv --skip-known data/job-board-holdout.csv \
  --output data/jobsgo-reviewed.csv
```

`--pages` chỉ mở rộng danh sách JobsGO. `--skip-known` dùng ID từ URL
đã lưu để bỏ qua tin cũ trước khi tải chi tiết.

### Bộ TiniX dùng cho đồ án phi thương mại

Nguồn là [Vietnamese Job Descriptions của TiniX AI](https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions)
theo [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
Bản nhập ngày 23/11/2026 dùng 2.800 bản ghi đầu của Dataset Viewer. Lệnh chỉ
giữ tin phần mềm năm 2026 có nhóm vị trí IT, địa điểm, công ty, lương VND
và kinh nghiệm tối thiểu. Kỹ năng được trích theo từ khóa trong yêu cầu.
Khoảng lương VND không ghi kỳ trả được hiểu là theo tháng. Tệp gốc chỉ có
năm, nên ngày đăng được để trống. Mỗi dòng giữ ID bản ghi và liên kết trang
Dataset Viewer để đối chiếu.

Có thể lưu các trang JSON của API Dataset Viewer `/rows` rồi nhập lại bằng
lệnh sau. Tệp đánh giá riêng dùng cùng định dạng như trước.

```sh
python3 -m it_market.import_tinix_jobs rows-*.json --output-dir data/import-preview
```

Báo cáo PDF và bảng MAE trên website vẫn dùng mẫu đánh giá của báo cáo
IT4930. Phần dự đoán từ CV dùng CSV dữ liệu mới.

### Thêm tin từ 123job

```sh
python3 -m it_market.crawl_boards \
  'https://123job.vn/vi%E1%BB%87c-l%C3%A0m-backend-developer' \
  --pages 2 --limit 30 --salary-only \
  --skip-known data/job-features.csv --skip-known data/job-board-holdout.csv \
  --output data/123job-reviewed.csv
python3 -m it_market.import_board_jobs data/123job-reviewed.csv --output-dir data/import-preview
```

Crawler đọc tin còn mở trên các trang 123job công khai. Trường kinh nghiệm
dạng `OccupationalExperienceRequirements, 24` được hiểu là 24 tháng. Kỳ
lương VND mặc định là tháng nếu tin không ghi khác. Ngày đăng được để trống
khi trang chỉ có ngày cập nhật hoặc thời gian tương đối. CSV giữ URL gốc,
ID tin và các kỹ năng nhận diện trong yêu cầu công việc. Chỉ dùng các tin đã
đối chiếu trước khi thay tệp dữ liệu chính bằng bản trong thư mục xem trước.

#### Nhập toàn bộ bản Parquet

Bản đầy đủ gồm 606.878 bản ghi và được lưu tại
`data/datasets/tinix-vietnamese-job-descriptions-679c3a1.parquet` trên
máy làm việc. Tệp nguồn không nằm trong Git. Tải từ
[bản cố định trên Hugging Face](https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions/blob/679c3a17347ff6ce769d9bf510c122a087493cf6/data.parquet).
SHA-256 là `4d5e11b58490edc40900386986de71e844cd9f0f3a5fc714418747f66462f834`.

```sh
python3 -m pip install pyarrow
python3 -m it_market.import_tinix_jobs \
  --parquet data/datasets/tinix-vietnamese-job-descriptions-679c3a1.parquet \
  --output-dir data/import-preview
```

Lần nhập toàn bộ bản cố định ngày 23/11/2026 bổ sung 156 tin IT phần mềm
năm 2026 vào bộ dữ liệu chính và 39 tin vào tập đánh giá. Bộ dữ liệu TiniX
và phần trích xuất được dùng trong phạm vi đồ án phi thương mại theo
CC BY-NC 4.0.

#### Mở rộng bộ phân tích lên 10.000 tin

```sh
python3 -m it_market.import_tinix_jobs \
  --parquet data/datasets/tinix-vietnamese-job-descriptions-679c3a1.parquet \
  --target 10000 --output-dir data/import-preview
```

Chế độ mục tiêu giữ nguyên các dòng hiện có và chọn thêm tin thật từ bản
Parquet TiniX 2022–2026. Đối chiếu theo ID bản ghi và theo chức danh, công
ty, địa điểm. Bộ lọc dùng ngành hoặc từ khóa chức danh kỹ thuật, loại các
vai trò ngoài phạm vi và giữ tin có địa điểm nhận diện được ở Việt Nam.
Luôn lưu lại nguồn, ID và trang của Dataset Viewer. Kỹ năng được trích
từ yêu cầu hoặc mô tả nếu có. Trường thiếu được giữ trống.

Bản ghép 10.000 dòng giữ nguyên 3.075 dòng trước đó và thêm 6.925 tin.
Tập chính ưu tiên tin có đủ lương và kinh nghiệm rồi lấy thêm tin để khảo
sát vị trí và kỹ năng. Các mức lương có kỳ trả mơ hồ ở hai đầu phân bố
được giữ nguyên văn và bỏ khỏi cột lương chuẩn hóa. Sau tiền xử lý có
8.883 tin được xếp nhóm IT và 5.326 tin đủ dữ liệu cho mô hình lương.
Tập đánh giá riêng có 527 tin. Báo cáo PDF và bảng MAE thuộc mẫu đồ án gốc.
