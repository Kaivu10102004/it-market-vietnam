# QUICKSTART

Dự án có 3 app web chạy độc lập. Mọi lệnh đều chạy từ **thư mục gốc** của dự án.

| App | Dành cho | Lệnh chạy | Địa chỉ |
| --- | --- | --- | --- |
| Website IT Market (Flask) | Người dùng cuối: xem báo cáo, phân tích CV | `python salary_site/app.py` | http://127.0.0.1:8766 |
| Phân tích dữ liệu (Streamlit) | Trình bày quá trình xử lý dữ liệu và mô hình | `streamlit run analysis/app.py` | http://localhost:8501 |
| Dashboard thu thập | Cào tin và theo dõi lượt cào | `python -m it_market dashboard` | http://127.0.0.1:8765 |

## Cài đặt (làm một lần)

Cần Python 3.11 trở lên.

```sh
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Windows (cmd)
.venv\Scripts\activate.bat
# macOS / Linux
source .venv/bin/activate

python -m pip install -r analysis/requirements.txt -r salary_site/requirements.txt
```

Mỗi lần mở terminal mới thì kích hoạt lại `.venv`. Nhấn `Ctrl+C` để tắt app.

## 1. Website IT Market

```sh
python salary_site/app.py
```

Chức năng:

- Xem báo cáo IT4930 (PDF) và các biểu đồ kỹ năng, lương, sai số mô hình.
- Tải CV (PDF có văn bản, DOCX hoặc TXT), sửa lại thông tin máy đọc được, rồi bấm **Phân tích hồ sơ**.
- Kết quả gồm điểm CV trên 100 (kỹ năng 50, kinh nghiệm 25, trình bày 25), lương ước lượng, tin tương tự, gợi ý sửa CV và kỹ năng nên học.
- So điểm trước và sau: đánh dấu kỹ năng đang có hoặc tải bản CV mới.

Lưu ý:

- CV chỉ được xử lý trong bộ nhớ, không lưu lại.
- Lần phân tích đầu phải huấn luyện mô hình lương nên chậm, có máy mất vài phút. Các lần sau nhanh.
- Không tải CV vẫn nhập tay được, nhưng không có điểm trình bày và điểm tổng.
- PDF dạng ảnh scan không đọc được chữ, cần nhập tay.
- Tin tuyển dụng lấy từ dữ liệu lịch sử, có thể đã đóng.

API: `POST /api/cv` (đọc CV), `POST /api/phan-tich` (phân tích hồ sơ), `POST /api/luong` (chỉ ước lượng lương).

## 2. App phân tích Streamlit

```sh
streamlit run analysis/app.py
```

Chức năng:

- **Tiền xử lý dữ liệu:** số tin qua từng bước, chất lượng trước và sau, xem dữ liệu đã xử lý.
- **Kỹ năng:** kỹ năng được yêu cầu nhiều nhất, theo nhóm vị trí, và các kỹ năng hay đi cùng nhau.
- **Dự đoán lương:** so sánh mô hình, kiểm tra overfitting, kết quả trên tập test, thử dự đoán.

Muốn tạo lại các bảng đánh giá trong `analysis/results/` (lệnh này ghi đè file cũ):

```sh
python analysis/model.py
```

## 3. Dashboard thu thập tin

```sh
python -m it_market dashboard
```

Chức năng:

- Chọn nguồn, nhập bộ lọc rồi bấm **Bắt đầu cào**.
- Xem số tin, trạng thái từng nguồn và nhật ký; bấm **Dừng** khi cần.
- Tải CSV của lượt cào (lưu trong `data/runs/`).

Lưu ý:

- Cần Internet. App này chỉ dùng thư viện có sẵn của Python.
- TopCV và VietnamWorks cần thêm feed được cấp quyền, hoặc file URL kèm `GEMINI_API_KEY`. Xem `README.md`.
- Tin vừa cào **chưa tự vào** website hay app Streamlit. Hai app đó đọc `data/job-features.csv`; cách nhập thêm dữ liệu xem trong `README.md`.

## Dữ liệu đang dùng

10.821 tin đầu vào, còn 10.782 sau lọc và bỏ trùng, trong đó 9.705 tin IT. Mô hình lương học từ 5.882 tin IT có đủ hai đầu lương và số năm kinh nghiệm.

## Chạy test

```sh
python -m unittest discover -s tests
```

## Đọc thêm

- `README.md`: cấu trúc thư mục, nguồn dữ liệu, cách thu thập và nhập bổ sung.
- `PLAN_PHAN_TICH_CV.md`: kế hoạch và tiến độ phần phân tích CV.

## Đo coverage Python

Từ thư mục gốc, kích hoạt môi trường ảo rồi chạy các lệnh sau với Python 3.11 trở lên.

```sh
python -m pip install -r requirements-test.txt
python -m coverage run -m unittest discover -s tests
python -m coverage report
python -m coverage html
python -m coverage json
```

Mở `htmlcov/index.html` để xem từng dòng và nhánh chưa chạy. Tệp `coverage.json` ghi riêng tỷ lệ dòng lệnh và tỷ lệ nhánh. Cột `Cover` của báo cáo tổng hợp tính cả hai. Cấu hình `.coveragerc` đo toàn bộ mã Python trong `analysis/`, `salary_site/` và `it_market/`, kể cả tệp chưa được gọi. JavaScript, CSS và HTML nằm ngoài phép đo này.

Để xem riêng phần phân tích CV và website Flask sau khi chạy toàn bộ test, dùng `python -m coverage report --include="analysis/cv_*.py,salary_site/*.py"`.

Các test Flask đọc `data/job-features.csv` của dự án khi nạp ứng dụng. Test mô hình chạy Random Forest nhỏ trên dữ liệu giả lập. Test thu thập mô phỏng phản hồi mạng và dùng thư mục tạm cho SQLite và CSV. Không cần bật server hay cung cấp API key.

## Thí nghiệm lương mở rộng và chế độ Voting

Dùng Python 3.12 trong môi trường ảo. Từ thư mục gốc, cài bộ phụ thuộc mở rộng một lần. Flask mặc định dùng Stacking và cho phép chuyển sang Random Forest. Lệnh dưới đây bật thêm Voting.

```sh
python -m pip install -r analysis/requirements-benchmark.txt -r requirements-test.txt
./analysis/run_extended.sh web
```

Mở http://127.0.0.1:8766/#uoc-luong. Ở lần dự đoán đầu tiên cho mỗi mô hình, ứng dụng sẽ huấn luyện trên dữ liệu hiện tại. Chọn Voting chỉ thay đổi kết quả lương. API nhận trường tùy chọn `salary_model` với giá trị `stack` (mặc định), `rf` hoặc `vote` khi bật Voting.

Các lệnh độc lập sau chạy lại kiểm thử và thí nghiệm. Thí nghiệm ghi đè các bảng tương ứng trong `analysis/results/extended/`. Dùng `--holdout` để đo lại kết quả cuối cùng trên 665 tin cho mô hình dẫn đầu theo MAE và cho Stacking. Các tệp có tiền tố `stack_` lưu kết quả đối chiếu bổ sung của Stacking. Nếu bỏ cờ này, lệnh chỉ cập nhật các bảng phát triển và giữ nguyên kết quả đánh giá cuối của lần trước.

```sh
./analysis/run_extended.sh test
python -m coverage report
python -m coverage html
python -m coverage json
./analysis/run_extended.sh --trials 20 --workers 4 --holdout
```

Trên macOS, script dùng thư viện OpenMP đi kèm scikit-learn nếu có. Nếu máy thiếu OpenMP, cài `libomp` trước khi chạy. Trên Windows PowerShell, dùng `$env:IT_MARKET_VOTING="1"` rồi chạy `python salary_site/app.py`. Chạy thí nghiệm bằng `python analysis/benchmark.py --trials 20 --workers 4 --holdout`. Đặt `$env:IT_MARKET_FULL_TESTS="1"` khi chạy kiểm thử mở rộng.
