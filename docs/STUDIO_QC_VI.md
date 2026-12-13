# Studio trên dev · kiểm tra tám ca LiDAR

Chạy `python scripts/start_demo.py` theo [README](../README.md) rồi chọn **QC (8)**. Studio mặc định bật hỗ trợ LiDAR cho hai nhóm research-guide và research-clean. [Legacy](DEMO_CASES_VI.md#tám-ca-legacy) có nhóm riêng và không tham gia bảng kết quả QC. Chỉ chạy `--sample` hoặc Docker mẫu vẫn dùng thuật toán cũ. Đặt `N1_LIDAR_ASSIST=0` khi khởi động để tắt hỗ trợ. Biến này không hoàn tác nhãn đã lưu.

## Thao tác trong UI hiện có

1. Chọn Demo nghiên cứu. Kiểm tra mốc đầu, đúng vật thể, hướng, đáy và điểm lẫn ở ba mặt chiếu. **Đề xuất khung kiểm tra** dùng các scan đã ghi để tìm khung tiếp theo. Nếu có hai mốc, V7 có thể đề nghị kiểm lại khung giữa trước. Gợi ý không xác nhận nhãn.
2. **Fit theo điểm** đề xuất nháp V7, giữ nguyên mốc nếu thiếu căn cứ. Dùng K để xác nhận sau khi kiểm tra. **Chạm đất** giữ chức năng hiện có. RGB chỉ hỗ trợ xác minh danh tính và che khuất.
3. Với Auto và hai mốc, V7 dùng scan từng khung giữa. Khi thiếu hỗ trợ, Studio giữ phương án nền và ghi `attributes.lidar_assist=baseline_fallback`. Không xem fallback là nhãn đã duyệt. Khi đối chiếu, kiểm tra trường này vì method_used của bản ghi lưu đường nội suy hoặc loại đuôi gốc.
4. Bật ngoại suy khi lưu mốc hai. V6 chỉ dùng lịch sử và thời gian đích. Số bước tối đa bằng khoảng cách hai mốc, giới hạn thêm 4 bước và 2 giây. Với hai mốc liên tiếp chỉ có +1. Khi mở +1, **Fit theo điểm** trên nháp chưa chỉnh sẽ thử bám bằng scan V6 trước khi dùng Fit V7.
5. Chế độ đánh giá có dữ liệu mốc riêng. Số khung chấm chỉ biểu thị số khung có thể đối chiếu. Ca 07 ở chế độ này chạy dự báo ngoại tuyến F21–29 để xem sai số theo thời gian, không phát hành 9 nhãn. Các thuật toán thử nghiệm V8–V12 không được chọn làm mặc định.

| Ca | Vật thể | Scene | Mốc nội suy | Đạt cả hai tiêu chí trước → sau |
|---|---|---|---|---|
|01|Xe tải|0916|12–19|0 → 6/6|
|02|Bus NUS thân liền|0916|20–23|0 → 2/2|
|03|SUV vào cua|0103|10–19|0 → 8/8|
|04|Xe đổi tốc|0553|21–29|0 → 5/5, thiếu tham chiếu F23–24|
|05|Che khuất|0916|0–2 và 8–13|0 → 5/5, Outside F4–5, không nối qua khoảng trống|
|06|Người đi bộ|1094|14–16|0 → 1/1|
|07|Sedan|0103|19–29|0 → 9/9, dự báo riêng dùng 19 và 20|
|08|Toyota|0757|13–29|0 → 15/15|

## Chạy lại trên bản dựng mới trước khi chỉnh nhãn

```sh
uv run --project backend --extra lidar python -B -m scripts.benchmark_studio_qc artifacts/demo artifacts/paired.csv
```

[CSV ghép từng khung](STUDIO_QC.csv) dùng bản sao SQLite riêng mỗi lượt, cùng mốc QC và cùng StudioService. Đối chứng là Auto và bounded CV trên dev 744b9cc khi tắt hỗ trợ. Bật hỗ trợ cho lượt sau. Hai lần chạy cho CSV giống nhau. [Danh sách ID](../research/yaw_qc/roster.json) và [nhãn](../research/yaw_qc/labels.json) là nguồn chấm. Không chuyển nhãn giữa đoạn vào bộ dự đoán.

| Phép thử | Đạt hình học | Đạt cả hình học và sát điểm | Sai số tâm XYZ trung bình (m) | IoU 3D trung bình |
|---|---|---|---|---|
| Nội suy | 4 → 51/51 | 0 → 51/51 | 1,3943 → 0,0210 | 0,4263 → 0,9568 |
| Dự báo +1 | 4 → 4/9 | 0 → 1/9 | 0,3170 → 0,2551 | 0,5538 → 0,5979 |
| CV ban đầu → nháp bám scan +1 | 4 → 9/9 | 0 → 9/9 | 0,3170 → 0,0082 | 0,5538 → 0,9646 |

Hình học yêu cầu sai số tâm ≤ 0,30 m, yaw ≤ 5°, IoU 3D ≥ 0,70 với xe trong bộ này và ≥ 0,50 với người đi bộ. Tập điểm chung phải khác rỗng, chiếm ít nhất 90% của từng tập trong hai hộp và cách mỗi mặt hộp dự đoán tối đa 10 cm. Dùng cả hai điều kiện như [pilot V7](../research/guide_v7/inputs.py).

Có 51/53 vị trí nội suy chấm được trong 9 đoạn tuyển chọn. Dự báo dùng hai khung liên tiếp đầu mỗi đoạn, riêng ca 04 dùng F25–26 để có F27 chấm được. Dòng cuối so với nháp CV chưa Fit, chưa đo mức cải thiện so với nút Fit cũ. Scan đích chỉ được mở cho bám xe hoặc chấm điểm. Chưa đo mốc người thật, thời gian so với CVAT hay khả năng khái quát. Không dùng 51/51 thay cho [kiểm toán nội suy dài](../research/Audit_before_V12/AUDIT_VI.md).
