# EgoFlow • Chẩn đoán trước V8

Mục tiêu là đặt hai mốc cách 16 bước, mọi hộp trung gian từ +1 đến +15 đều đúng ID và sát điểm LiDAR. Cho phép đọc các scan nằm giữa hai đầu. Không thêm keyframe, không đưa nhãn giữa vào bộ dự đoán. Đây là bài toán ngoại tuyến. Mở 71_SEGMENTS.html để xem từng khung.

## Vì sao còn một đoạn

Tái chấm khớp từng cờ valid và pass của 1.065 vị trí V7. 71 đoạn thuộc tập bổ sung, không gồm 8 cảnh demo QC. Đây là 71 trong 122 chuỗi đủ chiều dài gốc có hai đầu đủ tham chiếu. Tham chiếu dùng điểm trong hộp vật lý nuScenes sau khi bỏ 10 cm sát đáy, tối thiểu 6 điểm, biên mỗi chiều ≥8 cm và yaw nhãn gốc. Không có nhãn điểm độc lập. Đây là kết quả hồi cứu trên mini đã dùng phát triển.

| Điều kiện cộng dồn | Đoạn còn | Loại thêm |
|---|---:|---:|
| Đủ hai mốc |71|—|
| Đủ tham chiếu cho 15 khung |55|16|
| Đủ 15 hộp đầu ra |39|16|
| Tất cả đạt hình học |4|35|
| Tất cả đạt sát điểm |1|3|

Ở mức khung có 30 thiếu tham chiếu, 113 có tham chiếu nhưng không có hộp, 382 có hộp trượt hình học, 183 đạt hình học nhưng trượt độ sát, 357 đạt. Trung vị 5/15, 15 đoạn không đạt khung nào. 47 đoạn không đạt ngay +1, trong đó 3 thiếu tham chiếu. Trong 30 vị trí thiếu tham chiếu, V7 vẫn sinh 16 hộp. Không khẳng định đây là hộp đúng hoặc vật thể đã biến mất. Xếp riêng để tránh nhầm thiếu bằng chứng với lỗi mô hình.

Hình học yêu cầu sai số tâm XYZ ≤30 cm, yaw ≤5°, IoU 3D ≥0,70 đối với xe và ≥0,50 với người đi bộ. Độ sát yêu cầu giao hai tập điểm ≥90% từng tập, hở tối đa 10 cm đến sáu mặt từ điểm chung. Trong 382 khung trượt hình học có 277 lỗi tâm và 68 lỗi yaw. Trong 183 khung trượt độ sát có 136 hở mặt, 59 thiếu tinh khiết, 34 thiếu độ phủ. Các nhóm con có giao nhau. IoU tốt vẫn có thể trượt vì một điểm biên.

**Ca đối chiếu.** Z39 scene-0553, F0–F16, đạt 15/15. X2 scene-0061, F22 trượt duy nhất với 144 điểm tham chiếu, tâm lệch 0,120 m, yaw 0,5°, IoU 0,898 và hở 0,244 m. X7 thiếu hộp ở cả 13 khung có tham chiếu. Z94 xe buýt mất 13 hộp và trượt hình học hai hộp còn lại. Không gộp ba dạng sự cố này thành lỗi fit.

## Quan sát quan trọng

- V7 gọi bộ nội suy Auto để tạo tâm cho từng khung, rồi tìm điểm cục bộ. Trạng thái được tính từ hai mốc. Kết quả đo ở khung giữa chưa được dùng để giải lại quỹ đạo chung cho cả đoạn. Xem guide_v7/bench.py, v6.py, v7.py và studio/n1_02b/curve.py. Auto đã có Hermite có điều kiện.
- 39 đoạn có tâm vật lý dịch xa nhất ≤0,5 m so với đầu, chỉ 8 được bật trạng thái fixed. Đây là ngưỡng phân tích hồi cứu, không đồng nhất với trạng thái xe đỗ. 31 đoạn không bật không mặc nhiên là 31 lỗi phân loại. Trên nhóm này, trung vị sai số của nội suy tâm vật lý là 0,106 m, còn nội suy tâm cụm nhìn thấy là 0,368 m so với đích tương ứng. Phần thấy được thay đổi khi ego di chuyển. Không nên biến mọi thay đổi tâm cụm thành vận tốc.
- Khi tâm Auto từ hai mốc nhìn thấy lệch >1,5 m, chỉ 15/149 khung đạt, 64 khung không sinh hộp. Ở 113 khung thiếu hộp, trung vị 19 điểm và sai số Auto 2,43 m. Đó là liên hệ quan sát, chưa đủ quy trách nhiệm riêng cho độ thưa hoặc tìm kiếm.
- 22 khung trên 9 đoạn có dấu hiệu lẫn ID mạnh, gồm 17 người đi bộ, 4 bus, 1 car. Cờ này cần ≥4 điểm và trên nửa điểm hộp nằm trong một hộp khác, dưới 20% điểm thuộc tham chiếu đích. Không xác nhận chuyển ID thực sự. Hộp vật lý có thể chồng nhau.
- Số đạt theo nhóm gồm 227/578 ô tô, 32/115 xe tải, 16/90 bus và 82/252 người đi bộ. Đừng dùng cùng giả định thân cứng cho người và xe.

## Đã thử trên bản nghiên cứu riêng

| Phương án | Khung đạt /1035 | Đoạn đạt /71 | Cứu / phá so V7 |
|---|---:|---:|---:|
| V7 |357|1|—|
| Vùng chung hai đầu trong tọa độ global |309|4|78 / 126|
| Mở rộng vùng và loại nền |329|1|47 / 75|
| Thêm đồng thuận biên nhiều scan |327|2|49 / 79|

Ba phép thử dùng hai mốc, không xem nhãn giữa để chọn. Kích hoạt khi xe có hai tâm đầu cuối cách <2,5 m và góc lệch <3°. 36 đoạn kích hoạt, gồm 33 gần tĩnh và 3 dịch xa hơn theo kiểm tra hồi cứu. Các đoạn khác và khung không fit được dùng V7. Vùng chung dùng hộp bao hai đầu theo trục mốc đầu, đo lại biên trên điểm hiện tại. Cứu trọn Z8, Z30, Z116 và giữ Z39, nhưng không đạt điều kiện bảo vệ hộp cũ. Không chọn nhánh này làm mặc định.

Thử riêng ép Hermite theo hướng thân xe trên 38 đoạn xe có hai tâm quan sát cách trên 0,5 m. Trong 560 khung chấm được, 175 → 172, không cứu hộp nào, phá 3. Đây là kiểm tra một quy tắc, không loại trừ mọi mô hình đường cong.

### Thí nghiệm dùng đáp án để tách nguyên nhân

Các số sau không phải hiệu năng triển khai. Chỉ thay giá trị khi chấm. Giữ khung thiếu hộp là thiếu nếu phép thử cần hộp đầu vào.

- Biết tâm và hướng tham chiếu nhưng giữ kích thước V7 chỉ cứu 56 lỗi. Biết kích thước nhưng giữ pose chỉ cứu 42. Có thể làm mất hộp vốn đạt.
- Dùng tập giao điểm thật giữa hộp V7 và tham chiếu để fit lại với hướng V7 đạt 545 khung, 6 đoạn. Dùng toàn bộ điểm trong hộp tham chiếu và giữ hướng V7 khi đã có hộp đạt 834 khung, 26 đoạn. Đây là chỉ dấu mạnh về chọn điểm, cũng chịu thiên lệch vì nhãn đích được dựng từ chính biên điểm.
- Cho phép dùng hai hộp vật lý nuScenes đầy đủ ở đầu và cuối thay vì hai hộp ôm phần thấy, sau đó nội suy và cắt điểm theo quy tắc tạo tham chiếu, đạt 429 khung và 9 đoạn. Chỉ thay đầu vào chẩn đoán, không yêu cầu người dùng vẽ vào khoảng trống.
- Cho bộ chọn biết đáp án và chọn tốt nhất từng khung trong V7, V6, Auto thô, hai vùng fit và giữ vùng đầu chỉ đạt 447 khung, 4 đoạn. Chỉ đổi xếp hạng trên tập này không đủ. Không cộng các phép thử.

## Thiết kế nên thử tiếp

1. Tách trạng thái chuyển động và vùng thấy xuyên cả đoạn. Giữ hai đầu bất biến. So mô hình gần tĩnh và mô hình di chuyển bằng độ khớp bề mặt ở nhiều thời điểm, sau khi bù chuyển động ego. Đánh giá từng giả thuyết trên các scan không dùng xây mẫu. Không dùng khoảng cách giữa hai tâm nhìn thấy làm điều kiện duy nhất.
2. Với vật chuyển động, sinh nhiều cụm từ scan liền kề theo hai chiều. Dùng tốc độ có giới hạn theo thời gian thật, góc xoay liên tục, tương đồng mặt thấy được, chênh lệch giữa ứng viên tốt nhất và xe cạnh. Cho phép trạng thái mất đo mà không gán vị trí Auto làm phép đo. Giải toàn đường với hai đầu cố định rồi tinh chỉnh đồng thời tâm và yaw. Không đưa điểm scan khác vào hộp xuất.
3. Hình học ẩn chỉ để tìm đúng vật thể. Giữ nguyên nguyên tắc fit chặt XYZ hiện tại, kiểm mặt nào do điểm lẻ kéo dài, kiểm nền và xe cạnh. Khi thiếu bằng chứng, ghi thiếu và tính trượt ở khung có nhãn, không thêm mốc ngầm hoặc tự chuyển Outside.
4. Khóa V7, so lần lượt chỉ đổi quỹ đạo, chỉ đổi chọn điểm và kết hợp. Đo khả năng sinh ứng viên đúng trước khi chọn, số trọn đoạn trên 71 và 55, hộp cứu/phá, khung trống, lỗi ID và đoạn đúng liên tục từ +1. Giữ 1.595 mốc sạch và 51/51 hộp QC. Không duyệt nếu tăng trọn đoạn bằng cách giảm tổng hộp đạt hoặc phá hộp đúng có hệ thống. Xác minh bằng ID điểm và log chưa dùng phát triển trước khi tuyên bố khái quát.

## Cơ sở học thuật

- [Qi và cộng sự, CVPR 2021](https://openaccess.thecvf.com/content/CVPR2021/papers/Qi_Offboard_3D_Object_Detection_From_Point_Cloud_Sequences_CVPR_2021_paper.pdf) tách nhánh tĩnh và động trong gán nhãn offline. EgoFlow chỉ nên dùng chung trạng thái ẩn cho xe tĩnh.
- [Auto4D](https://arxiv.org/abs/2101.06586) khai thác quan sát cả quỹ đạo để tinh chỉnh đường đi và hình dạng.
- [SOTracker](https://arxiv.org/abs/2103.06028) kết hợp đăng ký điểm, tương ứng bề mặt, hình dạng và chuyển động.
- [CTRL, ICCV 2023](https://openaccess.thecvf.com/content/ICCV2023/papers/Fan_Once_Detected_Never_Lost_Surpassing_Human_Performance_in_Offline_LiDAR_ICCV_2023_paper.pdf) khai thác bám hai chiều và tinh chỉnh theo track. Các bài này dùng đầu vào và tiêu chí khác EgoFlow. Không dùng số liệu paper như cam kết đạt 15/15.

## Tái lập

Đặt thư mục V8_research cạnh guide_v7 gốc. Dùng dữ liệu và môi trường có sẵn. Chạy từ guide_v7.

```bash
source env.sh
for script in inspect_tracks probe path_test; do py -c "exec(open('../V8_research/$script.py').read())"; done
cd ../V8_research
py breakdown.py
py view.py
```

frames.csv dùng chord cho Auto từ mốc quan sát, không phải luôn tuyến tính. gap 999 là không có điểm chung. segments.csv có mẫu theo thứ tự +1 đến +15. Dấu chấm là đạt, G sai hình học, F chưa sát, dấu trừ thiếu hộp, ? thiếu tham chiếu. Các thử nghiệm đều là phân tích ngoại tuyến, chưa đổi Studio.

## Thử bổ sung • Kiểm khớp bề mặt có điều kiện

Chạy sau khi đã phân tích các ca Z30, Z116 và Z39. Đây là giả thuyết có chủ đích trên dữ liệu phát triển. Mã và ngưỡng trong guarded.py được khóa trước khi thử ngoài 183 ID. Bảng HTML vẫn hiển thị V7 và phép thử vùng cố định ban đầu. Xem guard.csv cho thử nghiệm mới.

Dùng trực tiếp [SciPy cKDTree](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.cKDTree.query.html) 1.16.3 trên CPU. Tham khảo cách kết hợp tương ứng điểm với hình dạng qua [LiDAR_SOT](https://github.com/tusen-ai/LiDAR_SOT) và phân biệt tĩnh/động của Qi. Tự viết phép đo đối xứng, không chạy nguyên tracker của paper. Không tăng điểm bằng RGB hoặc bằng scan tích lũy.

1. Chỉ xét xe, hai tâm cách tối đa 18 cm, yaw lệch tối đa 2°, nửa kích thước lệch tối đa 14 cm, mỗi mốc ≥30 điểm. Trong cả hai chiều, ≥78% điểm phải có láng giềng trong 14 cm. Các ngưỡng thử nghiệm chưa hiệu chuẩn ngoài mini.
2. Lấy điểm scan hiện tại nằm trong một trong hai hộp mở biên 1,5 cm. Cần khớp hai chiều với từng mốc ≥74%. Fit theo trục mốc đầu. Giữ V7 khi thiếu hộp gốc, tâm mới lệch trên 35 cm, tỷ lệ điểm chung dưới 85% hoặc chưa có bằng chứng hộp cũ vượt cả hai mốc trên 10 cm. Không thay hai mốc.
3. Trong 71 đoạn dài, 5 qua cổng đầu, 3 có thay đổi. 41 hộp đổi, 37 được cứu, 4 vẫn trượt, 0 chuyển từ đạt sang trượt theo phép chấm. 357 → 394/1035, 1 → 3/71. Z30 và Z116 cứu 15 mỗi đoạn, Z34 cứu 7. Chỉ hai log. Nội suy chính 460 → 476/1117, 15 → 17/163. Mốc nhiễu 299 → 299/1117 do cổng không mở. Không cộng hai bài có khung trùng nhau.
4. Kiểm tra lẫn điểm trên 41 hộp đổi. Z116 và Z34 không có cờ giao hộp khác trong các khung đổi. Z30 có 3.134 → 3.011 lượt điểm trong vùng giao với hộp khác qua 15 frame. F8 riêng hộp tham chiếu xe tải và hộp rơ-moóc 75bbb97a65 có 202 điểm chung. Hộp V7 có 209, nhánh mới 201. Chưa thể quy các điểm này cho một ID. Z30 chưa đủ căn cứ để công nhận đạt QC tay.
5. Trên 106 ID chưa thuộc danh sách 183, chỉ 1 đủ mốc ở cửa sổ đầu tiên. Khi chọn cửa sổ đầu tiên đủ hai mốc, 11 đủ điều kiện, không ca nào qua cổng. Chưa có kiểm chứng tích cực trên ID mới. Trên 33 ID cũ có cửa sổ khác không trùng thời gian với đoạn ban đầu, 12 có đủ mốc, 3 qua cổng trong cùng scene-0553. Trong 45 khung của ba đoạn đó, 15 → 38, cứu 23, phá 0, trọn đoạn 1 → 2. Đây là cùng vật thể và log đã biết.
6. Không thay V7. Không suy ra giảm thao tác hoặc giải quyết đường cong. Cần kiểm ID độc lập nhất là vùng nối đầu kéo và rơ-moóc. Thử tiếp nhánh xe động bằng khớp hai chiều từng scan, giữ giả thuyết cũ khi bất đồng. So sánh với V7 trên cùng 71 đoạn, báo riêng vật dịch >0,5 m và số hộp đúng bị phá.

Chạy từ guide_v7 sau khi nạp env.sh như trên.

```bash
shasum -a 256 -c ../V8_research/guard.lock
for script in testguard flagcheck transfer additional disjoint; do py -c "exec(open('../V8_research/$script.py').read())"; done
```
