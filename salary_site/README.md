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
huấn luyện lại Random Forest từ `data/job-features.csv` ở lần dự đoán đầu tiên.

CV có thể là PDF có văn bản, DOCX hoặc TXT UTF-8. Website trích xuất theo
từ khóa, cho phép chỉnh sửa mọi trường và chỉ giữ kết quả trong phiên trang
hiện tại. PDF scan có thể nhập thông tin bằng tay. Mô hình dự đoán lương
đăng tuyển từ mẫu nghiên cứu, chủ yếu gồm tin VietJobs năm 2025.

Ảnh văn phòng từ Unsplash, ảnh gốc có mã photo-1497366754035-f200968a6e72.
