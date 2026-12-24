# IT Market

Website xem báo cáo IT4930 và ước lượng lương đăng tuyển trong mẫu nghiên cứu.
Chạy từ thư mục gốc của dự án với Python 3.11 trở lên.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r salary_site/requirements.txt
python salary_site/app.py
```

Mở http://127.0.0.1:8766. Website đọc tệp PDF báo cáo ở thư mục gốc và
huấn luyện lại Stacking từ `data/job-features.csv` ở lần dự đoán đầu tiên. Bốn mô hình cơ sở gồm XGBoost, LightGBM, CatBoost và Ridge với TF-IDF. Một mô hình Ridge khác học cách kết hợp bốn dự đoán ngoài mẫu. Người dùng có thể chuyển sang Random Forest.

CV có thể là PDF có văn bản, DOCX hoặc TXT UTF-8. Website trích xuất theo
từ khóa, cho phép chỉnh sửa mọi trường và chỉ giữ kết quả trong phiên trang
hiện tại. PDF scan có thể nhập thông tin bằng tay. Mô hình dự đoán lương
đăng tuyển từ mẫu nghiên cứu, chủ yếu gồm tin TiniX giai đoạn 2022–2026.

Ảnh văn phòng từ Unsplash, ảnh gốc có mã photo-1497366754035-f200968a6e72.

Để so sánh với Voting, xem phần thí nghiệm mở rộng trong [QUICKSTART](../QUICKSTART.md). Khi chạy `./analysis/run_extended.sh web` với đủ thư viện, trang phân tích CV cho phép đổi mô hình mà vẫn giữ nguyên cách chấm hồ sơ.
