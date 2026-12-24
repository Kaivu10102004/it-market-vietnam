# IT Market — Phân tích thị trường tuyển dụng ngành IT Việt Nam

Đồ án Nhập môn Khoa học dữ liệu (IT4930) của Đại học Bách khoa Hà Nội. Dự án thu thập tin tuyển dụng, phân tích kỹ năng và lương đăng tuyển, rồi đưa kết quả vào website để người dùng xem báo cáo và ước lượng lương từ CV.

- [Bộ dữ liệu phân tích](data/job-features.csv) · [Tập đánh giá riêng](data/job-board-holdout.csv)
- [Báo cáo IT4930 PDF](<Báo cáo IT4930 - Thị trường tuyển dụng IT Việt Nam.pdf>) · [Bản Word để chỉnh sửa](<Báo cáo IT4930 - Thị trường tuyển dụng IT Việt Nam.docx>)
- [Ghi chép phân tích ngày 18/11/2026](BAO_CAO_PHAN_TICH.md)

## Những phần đã hoàn thành

| Phần | Kết quả hiện tại |
| --- | --- |
| Thu thập và nhập dữ liệu | Có CLI và dashboard theo dõi lượt thu. Công cụ đọc API, feed được cấp quyền và trang chi tiết qua Gemini. Có công cụ đọc trang tuyển dụng và ghép dữ liệu lịch sử từ các nguồn như VietJobs, Vn-IT-Job và TiniX. |
| Làm sạch và thống kê | Từ 10.821 tin đầu vào, quy trình giữ 10.782 tin sau lọc và loại trùng. Có 9.705 tin thuộc 15 nhóm vị trí IT và 6.729 tin IT có kỹ năng chính. Streamlit cho phép xem chất lượng dữ liệu, lọc kỹ năng và khám phá mô hình. |
| Đánh giá lương | Có 5.882 tin IT đủ hai cận lương và kinh nghiệm tối thiểu. Chia 4.705 tin huấn luyện và 1.177 tin kiểm tra. Trong 16 cấu hình, Stacking có RMSE thấp nhất (8,643 triệu đồng/tháng) và R² cao nhất (0,465). Website dùng Stacking làm mặc định. |
| Website IT Market | Hiển thị báo cáo PDF, biểu đồ kỹ năng, phân bố lương và sai số mô hình. Người dùng tải CV PDF có văn bản, DOCX hoặc TXT, sửa thông tin được gợi ý rồi nhận mức lương ước lượng và khoảng tham khảo. CV tải lên được xử lý trong bộ nhớ. |

## Cấu trúc thư mục

```text
.
├── it_market/                    # Thu thập, lưu và nhập dữ liệu
│   ├── __main__.py               # CLI, mở dashboard và xuất CSV
│   ├── sources.py, runs.py       # Nguồn thu thập, bộ lọc và điều phối lượt thu
│   ├── crawler.py, crawl_boards.py
│   │                             # Công cụ thu thập TechJobs và các trang tuyển dụng
│   ├── gemini.py, vietjobs.py    # Đọc URL bằng Gemini và nhập tin VietJobs
│   ├── extract.py, jd.py        # Phân loại chức danh và đọc mô tả tuyển dụng
│   ├── features.py              # Tạo CSV phân tích
│   ├── history.py, storage.py    # Kho SQLite và ghi CSV
│   ├── import_board_jobs.py, import_tinix_jobs.py
│   │                             # Ghép dữ liệu mới vào bản xem trước
│   └── dashboard.py, web/        # Giao diện theo dõi thu thập
├── data/
│   ├── job-features.csv          # Đầu vào chung của Streamlit và Flask
│   └── job-board-holdout.csv      # 665 tin giữ riêng để đánh giá
├── analysis/
│   ├── preprocess.py             # Chuẩn hóa và tạo các biến phân tích
│   ├── model.py                  # Chia tập, đánh giá và huấn luyện mô hình
│   ├── app.py                    # Giao diện phân tích Streamlit
│   └── results/                  # Bảng kiểm định chéo, kiểm tra và so sánh đặc trưng
├── salary_site/
│   ├── app.py                    # Flask, đọc CV, dự đoán lương và phục vụ PDF
│   ├── report_charts.py          # Tổng hợp số liệu cho biểu đồ báo cáo
│   ├── templates/
│   └── static/
├── Báo cáo IT4930 - Thị trường tuyển dụng IT Việt Nam.docx
├── Báo cáo IT4930 - Thị trường tuyển dụng IT Việt Nam.pdf
└── BAO_CAO_PHAN_TICH.md           # Ghi chép của một đợt phân tích trước
```

## Bắt đầu làm tiếp

Dùng Python 3.11 trở lên và chạy các lệnh từ thư mục gốc. Website và Streamlit đọc CSV đã có trong Git. Chỉ cần nguồn dữ liệu ngoài hoặc khóa API khi chạy phần thu thập hay nhập bổ sung. SQLite, các lượt thu, bản dữ liệu nguồn và tệp môi trường là dữ liệu cục bộ được Git bỏ qua.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r analysis/requirements.txt -r salary_site/requirements.txt
```

| Muốn làm gì | Chạy hoặc đọc từ đâu |
| --- | --- |
| Xem báo cáo và thử CV | `python salary_site/app.py`, sau đó mở `http://127.0.0.1:8766`. Luồng chính đi qua `POST /api/cv`, bước sửa hồ sơ và `POST /api/phan-tich` (điểm CV, lương, tin tương tự, gợi ý sửa). `POST /api/luong` vẫn dùng được nếu chỉ cần lương. |
| Kiểm tra dữ liệu và biểu đồ phân tích | `streamlit run analysis/app.py`. Bắt đầu ở `run_pipeline` trong `analysis/preprocess.py` để xem số dòng qua từng bước. |
| Tạo lại kết quả mô hình | `python analysis/model.py`. Lệnh ghi lại các CSV trong `analysis/results/`. Biểu đồ MAE của Flask đọc `analysis/results/test_title.csv`. |
| Sửa bộ thu thập hoặc thêm nguồn | Xem cách nguồn được đăng ký trong `it_market/sources.py`, rồi đối chiếu các lệnh và định dạng nhập ở bên dưới. Dashboard chạy bằng `python -m it_market dashboard`. |
| Cập nhật báo cáo | Sửa bản Word rồi xuất lại PDF cùng tên ở thư mục gốc. Mở `/bao-cao.pdf` trên Flask để kiểm tra bản đang được phục vụ. |

Khi bổ sung dữ liệu, xuất hoặc nhập vào thư mục xem trước và so sánh số tin theo nguồn, số bản trùng, số tin có lương và số tin dùng được cho hồi quy. Nếu thay CSV chính, chạy lại đánh giá và đối chiếu bảng kết quả, nội dung báo cáo, cùng số tin kiểm tra ghi trong `salary_site/templates/report_charts.html`. Kiểm tra một lượt từ tải CV đến kết quả để xác nhận website vẫn hoạt động với dữ liệu mới.

Tập 665 tin là tập giữ riêng cho đánh giá tiếp theo. Kết quả MAE hiện tại đến từ 1.177 tin được tách trong tập hồi quy. TiniX chiếm 5.278 trong 5.882 tin đủ dữ liệu cho bài toán lương. Mô hình phục vụ dự đoán từ CV được huấn luyện từ toàn bộ 5.882 tin đủ điều kiện. Khi đánh giá thêm, có thể dùng tập giữ riêng để đo sai số theo nguồn và kiểm tra độ bao phủ của khoảng tham khảo.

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

Chạy `python3 -m it_market export --features --output data/jobs-preview.csv` để xuất bản xem trước từ SQLite. Nếu bỏ `--output`, lệnh ghi vào `data/job-features.csv` và có thể ghi đè bộ dữ liệu phân tích đã ghép. File giữ chức danh và địa điểm, các khoảng lương và kinh nghiệm, danh sách kỹ năng và nguồn tin. Nếu có bản VietJobs gốc trên máy, tool giữ thêm quốc gia và lương nguyên văn, đồng thời dò từ khóa kỹ năng trong yêu cầu hoặc mô tả khi trường kỹ năng bị thiếu. Cột `skills_basis` cho biết cách lấy kỹ năng. Dòng VietJobs chưa phân loại được giữ trống `role`.

| Cột | Nội dung |
| --- | --- |
| `job_id`, `source`, `source_url` | ID, nguồn và liên kết đối chiếu khi nguồn cung cấp |
| `title`, `role`, `company`, `location`, `country` | Chức danh, nhóm vị trí, công ty, địa điểm và quốc gia |
| `skills`, `nice_to_have_skills`, `skills_basis` | Hai mảng JSON chứa kỹ năng chính và kỹ năng ưu tiên, kèm cách trích xuất |
| `experience_raw`, `experience_years_min`, `experience_years_max` | Kinh nghiệm theo nguồn và khoảng năm chuẩn hóa. Ví dụ `3+` có cận dưới bằng 3 và cận trên trống |
| `salary_raw`, `salary_min`, `salary_max`, `salary_currency`, `salary_period` | Lương nguyên văn, hai cận lương, đồng tiền và kỳ trả |
| `salary_min_vnd_month`, `salary_max_vnd_month` | Lương VND theo tháng. Lương VND theo năm được chia cho 12 |
| `posted_at`, `collected_at` | Ngày đăng theo nguồn và thời điểm thu thập theo UTC |

Ô trống biểu thị trường thiếu hoặc giá trị chưa chuẩn hóa được. `city` và `level` được tạo khi chạy `analysis/preprocess.py`. Với OPSWAT và KMS Technology, tool dò kỹ năng và kinh nghiệm trong phần mô tả tuyển dụng. Lương từ mô tả chỉ được ghi khi nhận diện được số tiền cùng đơn vị kỳ trả. Mẫu thu được phụ thuộc vào nguồn, truy vấn và số trang đã lấy. Điều khoản TechJobs.vn yêu cầu thỏa thuận trước khi dùng dịch vụ để huấn luyện mô hình. [Điều khoản TechJobs.vn](https://techjobs.vn/terms)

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

Với JobsGO, 123job và CareerViet khi được phép, `crawl_boards` ưu tiên Gemini URL Context nếu đã đặt `GEMINI_API_KEY` hoặc `GEMINI_ENV_FILE`. Trình thu thập kiểm tra quyền truy cập rồi tải trang. Mỗi yêu cầu Gemini chỉ gửi mã tin và URL chi tiết đã bỏ tham số truy vấn. Có thể phát sinh phí API. Dùng `--html-only` để chỉ phân tích HTML cục bộ. Chế độ `--saved` luôn đọc tại chỗ.

Nếu thiếu khóa, kết quả không hợp lệ hoặc Gemini báo lỗi, trình thu thập dùng HTML đã tải. Với `--salary-only`, nếu dữ liệu Gemini không đạt điều kiện mẫu lương, chương trình thử lại bằng bộ đọc HTML. Khi Gemini trả 429, chương trình dừng gọi Gemini trong lượt hiện tại. Khi chính website trả 401, 403 hoặc 429, trình thu thập dừng nguồn đó.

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

Bản đầy đủ gồm 606.878 bản ghi. Khi cần nhập lại, đặt tệp nguồn vào
`data/datasets/tinix-vietnamese-job-descriptions-679c3a1.parquet`. Tệp này nằm ngoài Git và có thể tải từ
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

#### Lọc tin IT để bổ sung báo cáo

```sh
python3 -m pip install pyarrow
python3 -m it_market.import_tinix_jobs \
  --parquet /duong/dan/toi/data.parquet \
  --enrich --review --output-dir data/tinix-enrich-preview
```

`--enrich` chọn tin giai đoạn 2022–2026 có chức danh phân loại được,
công ty và địa điểm nhận diện được ở Việt Nam. Với các chức danh kỹ thuật
bị gắn nhãn ngành khác, công cụ kiểm tra thêm nội dung tuyển dụng để
xác định nhóm vị trí. Công cụ đối chiếu ID TiniX
và khóa chức danh, công ty, địa điểm với cả hai CSV hiện có. Tin thiếu
lương hoặc kinh nghiệm vẫn dùng được để phân tích kỹ năng và vị trí.
Thêm `--exclude-pattern REGEX` để bỏ bản ghi khớp mẫu ở bất kỳ cột nào.

Thư mục xem trước có `tinix-new-it.csv` là phần bổ sung, `job-features.csv`
là bản đã ghép và `job-board-holdout.csv` là tập đánh giá mở rộng. Khi
chạy `--enrich` mà không đặt mục tiêu, công cụ giữ riêng khoảng 20% số
tin mới có đủ lương và kinh nghiệm. `--review` cũng xuất
`review-it-candidates.json` cho các tin chưa nhận diện được vai trò nhưng
có nhãn ngành IT hoặc ít nhất hai từ khóa IT trong phần mô tả hoặc yêu cầu.
Tệp rà soát ghi cột và từ khóa làm căn cứ. Duyệt các tin này trước khi
dùng trong phân tích.

#### Rà soát danh sách ứng viên TiniX

`it_market.review_tinix_jobs` đối chiếu danh sách ứng viên với bản Parquet theo
ID. Công cụ chỉ giữ tin có chức danh phù hợp với nhóm IT và có bằng chứng
tương ứng trong mô tả hoặc yêu cầu tuyển dụng. Các tin còn thiếu căn cứ
được ghi vào `review-it-remaining.json` để có thể rà tiếp.

```sh
python3 -m it_market.review_tinix_jobs \
  --parquet /duong/dan/toi/data.parquet \
  --review data/tinix-enrich-preview/review-it-candidates.json \
  --base data/tinix-enrich-preview/job-features.csv \
  --holdout data/tinix-enrich-preview/job-board-holdout.csv \
  --output-dir data/tinix-reviewed-preview
```

Trong đợt cập nhật hiện tại, nhóm rà 6.041 ứng viên và chọn 252 tin vào
CSV chính cùng 31 tin vào tập giữ riêng. Sau khi đối chiếu cả đợt bổ sung,
CSV chính tăng 823 tin và tập giữ riêng tăng 138 tin.

#### Nhập theo mốc số lượng

```sh
python3 -m it_market.import_tinix_jobs \
  --parquet data/datasets/tinix-vietnamese-job-descriptions-679c3a1.parquet \
  --target 11000 --output-dir data/import-preview
```

Chế độ mục tiêu giữ nguyên các dòng hiện có và chọn thêm tin thật từ bản
Parquet TiniX 2022–2026. Đối chiếu theo ID bản ghi và theo chức danh, công
ty, địa điểm. Bộ lọc dùng ngành hoặc từ khóa chức danh kỹ thuật, loại các
vai trò ngoài phạm vi và giữ tin có địa điểm nhận diện được ở Việt Nam.
Luôn lưu lại nguồn, ID và trang của Dataset Viewer. Kỹ năng được trích
từ yêu cầu hoặc mô tả nếu có. Trường thiếu được giữ trống.

Bộ phân tích hiện có 10.821 tin tuyển dụng. Các mức lương có kỳ trả mơ hồ
ở hai đầu phân bố được giữ nguyên văn và bỏ khỏi cột lương chuẩn hóa.
Sau tiền xử lý, có 9.705 tin thuộc nhóm IT và 5.882 tin đủ dữ liệu
cho bài toán lương. Báo cáo PDF và biểu đồ MAE sử dụng 1.177 tin kiểm tra
tách từ tập hồi quy. Tập đánh giá riêng có 665 tin.
