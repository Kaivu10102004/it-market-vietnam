# Báo cáo phân tích dữ liệu tuyển dụng IT Việt Nam

**Ảnh chụp dữ liệu ngày 18/11/2026.** Phân tích dùng [CSV đã trích xuất](data/job-features.csv).

## 1. Phạm vi và chất lượng dữ liệu

CSV có **2.148 dòng**, gồm 1.928 dòng lịch sử VietJobs và 220 dòng từ các lượt quét của tool. VietJobs được thu thập từ TopCV trong giai đoạn tháng 7–10/2025. File chứa cả các dòng VietJobs được gắn nhãn IT/kỹ thuật số nhưng chưa xác định được nhóm vai trò IT qua chức danh. [Bài báo VietJobs](https://arxiv.org/html/2603.05262v1#S6)

| Trường đã trích xuất | Toàn bộ CSV | Mẫu phân tích IT tại Việt Nam |
| --- | ---: | ---: |
| Tổng số dòng | 2.148 | 1.054 |
| Chức danh | 2.148 | 1.054 |
| Địa điểm | 2.147 | 1.053 |
| Kỹ năng | 2.030 | 1.025 |
| Kinh nghiệm chuẩn hóa theo năm | 2.051 | 957 |
| Lương có ít nhất một cận dạng số | 1.160 | 460 |
| Lương chuẩn hóa sang VND/tháng | 1.157 | 457 |

Mẫu phân tích chọn các dòng có `role` và thuộc phạm vi Việt Nam theo dữ liệu quốc gia của VietJobs hoặc theo phạm vi thu thập của tool. Ba dòng VietJobs ở Nhật Bản và Mỹ được loại khỏi mẫu phân tích. Khóa `source` và `job_id` duy nhất trong CSV. Một tin xuất hiện ở nhiều trang có thể còn được ghi nhiều lần.

## 2. Vị trí, địa điểm và kỹ năng

Các nhóm vị trí có nhiều tin nhất là **kỹ thuật phần mềm** (337), **dữ liệu và AI** (116), **vận hành IT** (105) và **kiểm thử** (95). Trong mẫu 1.054 dòng, địa điểm Hà Nội xuất hiện ở 532 tin, TP. Hồ Chí Minh ở 402 tin và Đà Nẵng ở 19 tin. Tin nêu nhiều địa điểm có thể được tính ở nhiều thành phố.

| Kỹ năng | Số tin nhắc đến | Tỷ lệ trên 1.054 tin |
| --- | ---: | ---: |
| Python | 229 | 21,7% |
| Git | 161 | 15,3% |
| Java | 154 | 14,6% |
| JavaScript | 127 | 12,0% |
| SQL | 114 | 10,8% |
| Docker | 113 | 10,7% |
| CI/CD | 110 | 10,4% |
| React | 95 | 9,0% |
| Linux | 90 | 8,5% |
| Kubernetes | 89 | 8,4% |
| PostgreSQL | 89 | 8,4% |

Mỗi kỹ năng được đếm tối đa một lần trên mỗi tin. Trong 220 tin từ lượt quét, Python (98), CI/CD (73), Agile (63), Git (62) và C++ (61) được nhắc nhiều nhất. Bosch và Grab đóng góp 131/220 tin, nên cơ cấu kỹ năng chịu ảnh hưởng đáng kể từ hai doanh nghiệp này. Bảng cho thấy tần suất trong mẫu thu được.

## 3. Kinh nghiệm và lương

Kinh nghiệm được chuẩn hóa cho **957/1.054 tin**. Các mức xuất hiện nhiều nhất trong trường gốc gồm 2 năm (247 tin), 3 năm (189 tin), 1 năm (172 tin) và không yêu cầu kinh nghiệm (98 tin). Các yêu cầu như “trên 5 năm” chỉ có cận dưới trong CSV.

Trong mẫu phân tích, **457 tin có đủ hai cận lương VND/tháng**. Lấy trung điểm của hai cận ở từng tin, trung vị là **20 triệu đồng/tháng**. Một nửa các trung điểm nằm trong khoảng **14–27,5 triệu đồng/tháng**. Mẫu này gồm 456 tin VietJobs năm 2025 và một tin TopCV do tool thu thập.

| Nhóm vị trí | Tin có hai cận lương VND/tháng | Trung vị trung điểm lương |
| --- | ---: | ---: |
| Kỹ thuật phần mềm | 146 | 18,5 triệu/tháng |
| Vận hành IT | 54 | 15 triệu/tháng |
| Kiểm thử | 44 | 20 triệu/tháng |
| Dữ liệu và AI | 40 | 22,5 triệu/tháng |
| Full stack | 23 | 23 triệu/tháng |
| Backend | 21 | 24 triệu/tháng |
| DevOps và cloud | 21 | 27,5 triệu/tháng |

| Cận dưới số năm kinh nghiệm | Số tin có hai cận lương | Trung vị trung điểm lương |
| --- | ---: | ---: |
| 0 năm | 59 | 10 triệu/tháng |
| Trên 0 đến dưới 2 năm | 118 | 15 triệu/tháng |
| Từ 2 đến dưới 4 năm | 243 | 23 triệu/tháng |
| Từ 4 năm trở lên | 37 | 40 triệu/tháng |

Mức lương công bố trong mẫu cao hơn ở các nhóm có yêu cầu kinh nghiệm cao hơn. Các nhóm đồng thời khác nhau về vai trò, cấp bậc và doanh nghiệp, nên mức chênh lệch chỉ mang tính mô tả.

## 4. Dữ liệu dùng cho phân tích tiếp theo

Toàn bộ CSV có **1.089 dòng** đủ chức danh, kỹ năng, kinh nghiệm và lương dạng số. Trong phạm vi Việt Nam, có **451 dòng** đồng thời có nhóm vai trò IT, địa điểm, kỹ năng, kinh nghiệm và lương VND/tháng. Dữ liệu lương tập trung vào VietJobs năm 2025 và những tin có công bố lương. Các ô lương thiếu được giữ trống để tránh ảnh hưởng thống kê.

Các bảng trên phù hợp để khám phá dữ liệu và xác định nhóm kỹ năng cần xem kỹ. Khi đánh giá một mô hình lương, cần báo riêng kết quả trên dữ liệu mới và theo dõi sai số theo nhóm vị trí. Mẫu lương hiện chỉ có một dòng từ các lượt quét có đủ trường trong phạm vi phân tích.
