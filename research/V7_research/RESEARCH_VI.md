# EgoFlow V7 • Nghiên cứu trước triển khai

**Quyết định đề xuất** — Giữ V6 làm đối chứng. Ưu tiên xác định điểm thuộc vật thể và kiểm từng mặt cuboid. Sau đó mới đánh giá việc đặt thêm mốc. Chưa triển khai V7.

## 1. Kiểm lại phép đo

Phân tích lại dữ liệu V6 trên nuScenes mini, 8 driving log. 183 ID gồm 8 ca QC và 175 vật thể dùng tham chiếu tự động. Mỗi phép thử chỉ có số mẫu đủ điều kiện riêng. Mã chẩn đoán chấm lại và kiểm khớp từng kết quả V6 ở 1.131 vị trí nội suy chính, 1.065 vị trí nội suy dài và 719 dự báo. Không dùng nhãn tương lai trong dự báo. Thử thay tham số bằng tham chiếu chỉ để chẩn đoán hồi cứu.

Tham chiếu tự động lấy các điểm trong hộp gốc, loại lớp 10 cm sát đáy rồi ôm biên theo yaw gốc. Tham chiếu có thể giữ điểm xe cạnh hoặc bỏ điểm bánh xe. Cả bộ chấm lẫn giải pháp dùng biên điểm nên dễ cùng mắc một lỗi. Đừng tối ưu trực tiếp theo nhãn này rồi kết luận đã đúng vật thể.

**Ưu tiên dữ liệu** — [Panoptic nuScenes](https://www.nuscenes.org/nuscenes?tutorial=lidarseg_panoptic) có nhãn điểm theo lớp, cá thể và track. Không tìm thấy panoptic trong thư mục nuScenes hiện có. Nếu lấy được bản tương ứng, kiểm thứ tự điểm, token và đối chiếu ID trước khi dùng để chấm. Không cho thuật toán thấy nhãn điểm. Nếu chưa có, dùng mẫu QC tay độc lập gồm cả khung đúng, khung sai, gần đất, sát xe khác và mất quan sát. Giữ nguyên tập đầy đủ làm đối chiếu. Không tự đồng nhất hộp vật lý nuScenes với hộp ôm điểm nhìn thấy.

## 2. V6 trượt ở đâu

Trong 122 chuỗi đủ chiều dài gốc có 71 chuỗi đủ hai mốc. Chỉ 55/71 có tham chiếu ở cả 15 khung giữa. 1/71 đạt toàn đoạn theo phép đếm bảo thủ, tương ứng 1/55 nếu chỉ xét đoạn chấm đủ. 30 vị trí thiếu tham chiếu tách khỏi 1.035 vị trí chấm được.

| Trong 1.035 vị trí chấm được | Số khung |
|---|---:|
| Không xuất hộp |113|
| Có hộp nhưng trượt hình học |411|
| Đạt hình học nhưng trượt độ sát điểm |190|
| Đạt cả hai |321|

Hình học gồm sai số XYZ ≤30 cm, yaw ≤5° và IoU ≥0,70 cho xe ô tô hoặc ≥0,50 cho người và xe hai bánh. Sát điểm còn cần giao hai tập điểm ≥90% từng tập và độ hở cả sáu mặt ≤10 cm tính trên điểm chung. Trong 190 khung, 153 hở mặt, 77 trượt độ tinh khiết, 27 thiếu độ phủ. Các lỗi chồng lấn. 90 hở theo chiều rộng, 60 theo chiều dài, 64 theo chiều cao. Chỉ 32 hở riêng chiều cao. Điểm chung là đại lượng của bộ chấm, chưa khẳng định mọi mặt hở đều chứa khoảng trống thật. Nếu nới ngưỡng 10 lên 20 cm, số đạt tăng từ 321 lên 368 mà không đổi một hộp nào. Giữ 10 cm.

| Thay riêng bằng tham chiếu, giữ phần còn lại | Nội suy chính cứu /688 trượt | Dài cứu /714 | Dự báo cứu /703 |
|---|---:|---:|---:|
| Z |19|15|4|
| Tâm XYZ |65|38|18|
| Quaternion đầy đủ |10|14|1|
| Kích thước |41|41|6|
| Tâm và quaternion |74|54|28|

Không cộng các dòng. Không sinh hộp cho khung trắng. Đây là số cứu được khi giữ nguyên phần còn lại, không phải trần của thuật toán có refit. Cột yaw trong diagnostics.csv thay quaternion đầy đủ.

**Mặt đường** — So khớp 903 khung dài cùng có hộp và ước lượng nền. Cờ gần đường tăng 150 → 158. Trong 16 khung trước đúng nay sai, 5 có thêm cờ nền. Ở nội suy chính, 4/12 có thêm cờ nền. Cờ là ít nhất một điểm trong vòng 8 cm quanh mặt đường ước lượng, có thể trúng bánh xe. Không cắt cố định 8 cm. Thử ước lượng nền cục bộ ngoài cụm, kiểm độ dốc, độ phẳng và độ ổn định trước khi loại. [Patchwork++](https://arxiv.org/abs/2207.11919) cung cấp cơ sở cho ngưỡng thích ứng và xét lại điểm nghi ngờ. Chưa chạy thư viện này trên EgoFlow.

## 3. Một mốc thêm đáng giá bao nhiêu

Chạy lại V6 cùng hai đầu, thêm đúng mốc tham chiếu giữa ở 71 đoạn, nội suy lại riêng từng nửa. Loại chính vị trí mốc bổ sung khỏi cả hai vế. Trên 964 khung còn chấm được, 304 → 359 đạt, cứu 85 và phá 30. 32 đoạn tốt hơn, 31 ngang, 8 tệ hơn. Riêng một log đóng góp 27/55 khung tăng ròng. Tính toàn đoạn kể cả mốc giữa chính xác, 1 → 2 đoạn đạt. Đây là thử nghiệm với mốc lý tưởng, chưa có người dùng. Chưa biết giá trị ròng theo giây.

V7 chỉ nên đề nghị mốc nếu có bằng chứng đủ để người dùng vẽ. So ba cách trên cùng ngân sách tối đa một mốc. Giữ hai đầu, thêm giữa, hoặc gợi ý theo bất đồng hai chiều và độ rõ cụm. Phân biệt gợi ý sau mốc đầu dùng scan có sẵn với gợi ý sửa khi đã có hai đầu. Khi chấm nhiều vị trí mốc khác nhau, báo cả số ô đạt trên tập cố định, số mốc tay, khung tự động được cứu/hỏng và thời gian. Có quyền bỏ qua đề xuất. [LATTE](https://arxiv.org/abs/1904.09085) là tiền lệ đo hiệu suất gán nhãn và chất lượng cùng lúc. Kết quả tốc độ của họ không chuyển trực tiếp sang EgoFlow.

## 4. Thí nghiệm V7 đề xuất

1. **Tách điểm và fit.** So V6, V6 thêm lọc nền, V6 thêm chọn cụm, rồi kết hợp. Dùng cụm liên thông theo khoảng cách quét, kiểm cạnh bên và mặt tiếp giáp xe khác. Chỉ dùng điểm scan hiện tại để đặt biên. Bảo vệ mốc người dùng, chỉ tạo nháp. Đo purity/recall theo ID điểm độc lập, cờ nền, độ hở từng mặt và số hộp đúng bị phá.
2. **Nội suy.** Giữ cứng hai mốc. Ghép cụm liên tiếp theo cả hai chiều, dùng độ khớp để cân giữa quan sát và chuyển động. Khi hai chiều theo hai xe khác nhau, dừng và báo khung có cụm rõ gần đó. Không ghép qua Outside. [SOTracker](https://arxiv.org/abs/2103.06028) kết hợp đăng ký điểm, hình dạng và chuyển động. [Fan và cộng sự, ICCV 2023](https://openaccess.thecvf.com/content/ICCV2023/papers/Fan_Once_Detected_Never_Lost_Surpassing_Human_Performance_in_Offline_LiDAR_ICCV_2023_paper.pdf) dùng dữ liệu toàn track để tinh chỉnh pose. Chỉ mượn ý tưởng ổn định trạng thái. Không lấy kích thước toàn xe đè lên phần thấy được.
3. **Forward.** Trên 719 dự báo, trung vị sai số tâm 0,491 → 0,433 m, P90 2,282 → 1,616 m. 7/8 log giảm sai số trung bình. Tuy nhiên chỉ 16/719 hộp đạt sát điểm. Khi chưa có scan, đo tâm, góc, sai số theo horizon và tỷ lệ cụm đúng nằm trong vùng tìm kiếm với ngân sách cố định. Sau khi có scan, đo đúng ID và fit trên +1 đến +4, không reset theo nhãn từng bước. [Mã Open3DSOT](https://github.com/ghostish/open3dsot) là đối chứng tiềm năng cho bám khi có scan, không dùng làm bằng chứng dự báo mù.
4. **Dừng có điều kiện.** Không thay V6 nếu phá mốc chuẩn, tăng nhầm ID, giảm độ phủ để tăng điểm, hoặc cải thiện chỉ trên một log. Khóa tiêu chí trước khi mở log mới. Báo theo log, theo vật thể và toàn đoạn. Nếu không có log mới, chỉ báo hồi cứu. Đo người thật theo thứ tự đối trọng, ghi thời gian tới cùng chuẩn nghiệm thu, mốc, lượt sửa và phiên chưa hoàn thành. Không suy thời gian tiết kiệm từ số hộp.

## Tái lập

Từ guide_v6 trên máy có dữ liệu gốc, chạy các lệnh sau. Kết quả ghi sang thư mục V7_research cùng cấp.

```bash
source env.sh
py -c "exec(open('../V7_research/diagnose.py').read())"
py -c "exec(open('../V7_research/faces.py').read())"
py ../V7_research/stats.py
py ../V7_research/paired.py
```
