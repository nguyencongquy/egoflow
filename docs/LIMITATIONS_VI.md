# EgoFlow · Những vấn đề chưa giải quyết trước V12

**Quyết định hiện tại** — Giữ Studio 58942 làm đối chứng. Dùng các nhánh nghiên cứu để đề xuất và truy nguyên lỗi. Chưa cho phép tự thay hộp đã xác nhận. Chưa có dữ liệu đủ để công bố mức tiết kiệm thời gian hoặc ưu thế so với CVAT.

## 1. Vì sao điểm từng hộp tăng nhưng đoạn chính xác vẫn chỉ 1/71?

Mục tiêu demo là đặt hai mốc cách 16 bước rồi kiểm tra 15 khung bên trong. Một đoạn đạt khi cả 15 khung đều đạt, không có mốc bổ sung. Tập này dùng mốc từ tham chiếu, không mô phỏng đầy đủ sai số của người vẽ.

| Tầng đánh giá | Khung đạt | Đoạn đạt đủ |
|---|---:|---:|
| V7 | 357 | 1 |
| V8 QC | 369 | 1 |
| V9 QC | 398 | 1 |
| V10 QC | 417 | 1 |
| V11 QC | 426 | 1 |

V8–V11 QC là các bản sao tích lũy có đối chiếu đáp án. Đây là cận kết quả sau kiểm tra của quy trình đã dùng, không đo khả năng tự sửa độc lập. Trong 69 hộp tăng thêm, 68 thuộc đoạn V7 vốn đúng tối đa 9/15. Không có cải thiện ở các đoạn vốn đạt từ 13/15. Một lỗi ở giữa vẫn làm cả đoạn trượt.

183 track ban đầu có 122 cửa sổ đủ nhãn gốc liên tiếp cho phép thử dài. 51 cửa sổ không dựng được một trong hai mốc theo điểm. Còn 71 đoạn trên 8 driving log, khác với 8 cảnh demo. Trong 1.065 vị trí, 1.035 có tham chiếu và 922 có cả dự đoán lẫn tham chiếu.

| Lý do đầu tiên khiến đoạn trượt | Số đoạn | Ý nghĩa |
|---|---:|---|
| Thiếu tham chiếu giữa hai mốc | 16 | Không thể chứng minh toàn đoạn đúng |
| Đủ tham chiếu, thiếu đầu ra | 16 | Không có hộp để chấm ở một số khung |
| Đủ cặp nhưng sai hình học | 35 | Tâm, hướng hoặc IoU vượt ngưỡng |
| Đạt hình học nhưng trượt theo điểm | 3 | Không đủ điểm chung hoặc biên hở |
| Đạt trọn vẹn | 1 | Z39, xe đứng yên |

Đếm mỗi đoạn đúng một lần theo thứ tự trên. Trong 32 đoạn có dịch chuyển XY lớn hơn 0,5 m so với đầu, 12 thiếu tham chiếu, 13 thiếu hộp và 7 trượt hình học. Bao gồm 18 xe và 14 người đi bộ. Xem [71 đoạn](../research/Audit_before_V12/segments.csv) và [từng bước](../research/Audit_before_V12/stages.csv).

## 2. Nhãn nào được dùng làm chuẩn?

Hộp gốc nuScenes mô tả vật thể. Hộp tham chiếu của nghiên cứu lấy điểm trong hộp gốc, bỏ 10 cm dưới đáy và lấy các cực trị theo hướng gốc. Cần tối thiểu 6 điểm, độ trải mỗi trục từ 8 cm. Kết quả mô tả phần quan sát được. Tâm có thể trôi khi góc nhìn đổi dù vật thể đứng yên. Đây là nhãn thay thế, chưa có xác minh tay từng điểm.

- 395/1.035 tâm lệch tâm hộp gốc hơn 30 cm. IoU trung vị giữa hai định nghĩa là 0,447. Có 142 hộp với một chiều dưới 30 cm.
- 166 khung có một điểm cực trị mà bỏ đi có thể làm dịch tâm trên 30 cm theo một trục. Đổi phần cắt đáy từ 10 xuống 5 cm làm 84 quyết định đổi chiều.
- 39/922 khung có điểm đồng thời thuộc hai hộp tham chiếu. 132/848 khung ước lượng được nền có điểm tham chiếu bị bộ lọc đánh dấu thấp. Đây là dấu hiệu cần xét lại, không đủ kết luận tất cả đều gán sai.

**Khi gán nhãn** — Xem scan hiện tại và ba hình chiếu. Kiểm tra điểm đất, mặt bên, hai đầu xe và vật thể khác. Dùng khung kề để kiểm ID, hướng và sự thay đổi góc nhìn. RGB giúp đối chiếu ID và che khuất. Không dựng hộp 3D từ RGB khi scan không có căn cứ. Một hộp trống có thể do lệch tâm. Kiểm tra vùng lân cận trước khi đánh dấu mất quan sát. Không xác nhận hoặc tự điền nếu thiếu bằng chứng. Ghi nguyên nhân riêng khi không xác định được. Theo quy ước demo, che một phần dùng Occluded, che hoàn toàn đã kiểm tra trên cả hai nguồn dùng Outside. Không tự suy Outside chỉ từ số điểm bằng 0. Xem [guideline](../research/LABELING_GUIDE_VI.md) và [schema nuScenes](https://github.com/nutonomy/nuscenes-devkit/blob/master/docs/schema_nuscenes.md).

## 3. Fitting và chạm đất có thể phá một kết quả tốt

| Track | Hiện tượng tái lập | Cách kiểm lại |
|---|---|---|
| Z30, scene-0553 | Auto 15/15 xuống 0/15 sau fit. Trung vị 295 điểm dư sau fit đầu. F8 có 202 điểm chung với hộp trailer. | Xác định ranh giới xe tải và rơ-moóc trước khi gán lỗi cho tracker. |
| Z116, scene-1100 | 14/15 xuống 0/15. Khe biên trung vị tăng từ 3,5 cm lên 19,2 cm. | Kiểm cả hai mặt bên, giữ Auto trong tập phương án. |
| X2, scene-0061 | 14/15. F22 có 99,3% điểm chung và IoU 0,898 nhưng khe hở 24,4 cm. | Kiểm điểm cực trị và lựa chọn hộp, vì kho V10 và V11 đều có ứng viên đạt. |
| Z39 | 15/15 qua các tầng | Khóa làm ca hồi quy. |

Cả 922 hộp đều sát các điểm của chính mình trong 10 cm. Có 277 hộp không đạt khi chỉ xét điểm chung với tham chiếu. Hộp có thể ôm nhầm cụm mà vẫn trông sát. Không ép hạ đáy khi mặt đường thiếu điểm hỗ trợ. Xem [kiểm tra nguồn điểm](../research/Audit_before_V12/source_check.csv).

## 4. Nội suy dài, phanh, chuyển hướng và mất ID

Hai trạng thái đầu và cuối không xác định duy nhất thời điểm phanh, dừng hay bán kính cua. Trộn tâm phần nhìn thấy với vị trí vật lý của xe còn gây ra vận tốc giả. Khi chỉ thấy một mặt, co hộp theo từng scan làm hình dạng và tâm thay đổi cùng nhau.

V11 căn chỉnh các scan có hộp rồi tìm hỗ trợ ở những khung xung quanh. Nhánh này duyệt lại những khung đã phát hộp. Khi mất quan sát, nó không tự khôi phục khung trống. Trong 113 khung có tham chiếu nhưng thiếu đầu ra, 37 bị loại vì độ trải, 32 vì khoảng cách, 31 vì cụm và 13 vì thưa điểm. Chọn phương án tốt nhất bằng đáp án trong toàn bộ các tầng đã kiểm chỉ đạt 6/71 đoạn, tất cả gần tĩnh. Đó là giới hạn của tập ứng viên đã lưu.

V11 chọn hạng đầu đạt 341/706 so với 330/706 của V10, nhưng sẽ làm hỏng 20 hộp đúng nếu thay luôn. Trên 89 lỗi lịch sử, số khung có phương án đạt giảm từ 15 xuống 10. Quy tắc mở rộng chỉ đề xuất 32 lần, 9 đạt. Quy tắc được xây sau khi xem kết quả trên mini. Xem [V11](../research/V11/REPORT_VI.md) và [đối chiếu](../research/V11/before_after.csv).

## 5. Dự đoán tiến và khuyến nghị mốc tiếp theo

- **Dự báo chưa có scan mới** chỉ được dùng lịch sử. Một hộp đơn lẻ không đủ xác định tốc độ. Trong 50 ca chuyển động lịch sử, chưa đạt chuỗi liên tục đến +4. Không dùng khung tương lai để báo kết quả dự báo.
- **Tracking khi scan đến** có thêm quan sát, nhưng dễ nhảy sang xe khác. SOL08 tạo được phương án đạt strict ở 458/602 cặp chuyển động đủ điểm, sau rút gọn còn 185, chọn đúng 49, phát được 28. Cải thiện khung đầu chưa giải quyết chuỗi. Xem [SOL08](../research/history/07-Sol08-Center/BEFORE_AFTER_VI.md).
- **Đuôi ngoại suy Studio** giới hạn đồng thời số khung và thời gian. Không hứa có đủ bốn hộp khi timestamp thực vượt hai giây. Phân biệt nháp và hộp đã lưu.
- **Khuyến nghị mốc** chưa đủ tin cậy để hứa khoảng an toàn theo vật thể. Trong nghiên cứu hồi cứu, 211/687 đoạn có một khoảng dài hơn đạt sau khi khoảng ngắn hơn trượt. Mốc người dùng nhiễu gây sai lệch lớn. Chỉ dùng gợi ý để ưu tiên kiểm tra, cho phép từ chối. Xem [nghiên cứu mốc](../research/history/02-Keyframe-Study/BENCHMARK_VI.md).

## 6. Tiêu chuẩn nghiệm thu và giới hạn demo

Đánh giá hiện tại đòi hỏi sai tâm XYZ ≤0,30 m, yaw ≤5°, IoU 3D ≥0,70 với xe và ≥0,50 với người đi bộ, điểm chung ≥90% tập lớn hơn và khoảng hở lớn nhất tới sáu mặt ≤10 cm. Chỉ xét hình học đạt 600 hộp, 4 đoạn. Nới tỷ lệ điểm xuống 80% và khe tới 20 cm đạt 514 hộp, 2 đoạn. Chỉ xét IoU ≥0,95 đạt 158 hộp và 0 đoạn. Đây là các phép thử riêng. Không thay ngưỡng sau khi xem kết quả.

Kiểm toán luồng công việc từng ghi nhận TR-09 thiếu trạng thái tiếp nhận QC, TR-10 có thể phát hành thiếu nhãn, TR-11 thiếu preview đa vật thể và TR-12 cần thêm lệnh để mở nháp sau đuôi. Chưa xác nhận lại các lỗi này đã được khắc phục. Xem [ma trận nghiệm thu](../research/history/08-Effort-Audit/TRACEABILITY_VI.md). Kiểm thử phần mềm qua không chứng minh nhãn LiDAR đạt chuẩn.

## 7. Thứ tự kiểm chứng tiếp theo

1. Khóa tiêu chí trước đánh giá. Đối chiếu độc lập từng điểm ở Z30, Z116, X2 và khung nhạy với ngưỡng mặt đường.
2. Giữ kết quả Auto cạnh tranh với fit. Khóa hộp đã xác nhận. Đếm cả số hộp đúng bị phá và suy giảm IoU dù vẫn đạt.
3. Kiểm tra riêng khả năng lấy lại đúng ID sau gián đoạn. Không điền khung thiếu bằng chứng chỉ để tăng độ phủ.
4. Tách log mới chưa dùng trong phát triển. Đặt mốc bằng người thật. Chấm đủ chuỗi, ghi số mốc bổ sung, số lần chỉnh, thời gian và lỗi ID.
5. Chỉ công bố mức giảm công sức khi EgoFlow và CVAT dùng cùng dữ liệu, công cụ tương đương, cùng tiêu chuẩn đầu ra và có phiên đo hợp lệ. Xem [quy trình pilot](../research/history/08-Effort-Audit/PILOT_PROTOCOL_VI.md).

Nguồn đối chiếu thiết kế gồm [Auto4D](https://arxiv.org/abs/2101.06586), [LabelFormer](https://proceedings.mlr.press/v229/yang23e.html), [DetZero](https://openaccess.thecvf.com/content/ICCV2023/papers/Ma_DetZero_Rethinking_Offboard_3D_Object_Detection_with_Long-term_Sequential_Point_ICCV_2023_paper.pdf) và [LiDAR-SOT](https://github.com/tusen-ai/LiDAR_SOT). Số liệu trên lấy từ thí nghiệm EgoFlow. [Hướng dẫn tái lập](../research/README.md) · [Báo cáo kiểm toán](../research/Audit_before_V12/AUDIT_VI.md).
