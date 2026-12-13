import { BenchmarkResults } from "./BenchmarkResults";

export function ResearchStory() {
  return (
    <article className="story-chapters" aria-label="Nghiên cứu EgoFlow">
      <section className="story-chapter" id="chapter-problem">
        <div>
          <p className="story-label">01 · Giới thiệu</p>
          <h2>Một xe, nhiều khung hình</h2>
          <p>
            Ngay cả một chiếc xe đang đỗ cũng đổi vị trí trên màn hình khi xe mang cảm biến chạy qua. Nếu vẽ lại
            hộp 3D ở mỗi khung, người gán nhãn phải liên tục căn tâm, kích thước và hướng xe.
          </p>
          <p>
            EgoFlow cho phép đặt mốc ở một số khung rồi kiểm tra các hộp do hệ thống đề xuất. Câu hỏi của nhóm
            là liệu hai mốc có đủ để giữ đúng vật thể trên cả đoạn đường.
          </p>
        </div>
        <figure className="story-strip" aria-label="Cùng một xe ở năm khung hình liên tiếp">
          <div>
            <b>F0</b>
            <i></i>
          </div>
          <div>
            <b>F1</b>
            <i></i>
          </div>
          <div>
            <b>F2</b>
            <i></i>
          </div>
          <div>
            <b>F3</b>
            <i></i>
          </div>
          <div>
            <b>F4</b>
            <i></i>
          </div>
          <figcaption>Mỗi khung có vị trí quan sát khác nhau.</figcaption>
        </figure>
      </section>
      <section className="story-chapter" id="chapter-method">
        <div>
          <p className="story-label">02 · Phương pháp</p>
          <h2>Hai mốc cho cùng một xe</h2>
          <p>
            Người gán nhãn xác nhận hộp ở F0 và F4 với cùng một ID. Studio dùng vị trí và hướng của xe thu dữ
            liệu để đưa cả hai hộp về cùng hệ tọa độ, rồi nội suy theo thời gian và chiếu kết quả về từng khung
            LiDAR.
          </p>
          <p>
            Ở chế độ tự động, Studio có thể dùng đường cong Hermite cho xe đổi hướng và chuyển sang đường thẳng
            khi đường cong thiếu tin cậy. Người gán nhãn xem lại ba hình chiếu và đặt thêm mốc ở nơi hộp lệch
            khỏi cụm điểm.
          </p>
        </div>
        <figure className="anchor-story">
          <ol>
            <li>
              <strong>F0</strong>
              <span>car-001</span>
              <small>Mốc người dùng đặt</small>
            </li>
            <li className="draft">
              <strong>F1–F3</strong>
              <span>car-001</span>
              <small>Ba hộp nội suy</small>
            </li>
            <li>
              <strong>F4</strong>
              <span>car-001</span>
              <small>Mốc người dùng đặt</small>
            </li>
          </ol>
          <figcaption>
            Có thể bắt đầu từ F4 rồi quay lại F0. Các hộp giữa hai mốc là nháp cần duyệt. Khi bật ngoại suy,
            Studio còn có thể dự đoán sau mốc cuối, tối đa 4 khung trong 2 giây và không vượt khoảng cách hai
            mốc.
          </figcaption>
        </figure>
      </section>
      <section className="story-chapter" id="chapter-data">
        <div>
          <p className="story-label">03 · Kết quả nội suy</p>
          <h2>Bao nhiêu đoạn đúng cả 15 khung?</h2>
          <p>
            Nhóm kiểm tra 71 đoạn trên nuScenes mini. Mỗi đoạn có hai mốc tham chiếu cách nhau 16 bước. Cả 15
            khung ở giữa phải đạt yêu cầu về tâm, hướng, độ giao nhau của hộp và độ khớp với điểm LiDAR.
          </p>
        </div>
        <figure className="audit-story">
          <table>
            <caption>Kiểm toán trước V12 · 1.065 vị trí</caption>
            <thead>
              <tr>
                <th scope="col">Phiên bản</th>
                <th scope="col">Hộp đạt</th>
                <th scope="col">Đoạn đạt</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">V7</th>
                <td>357</td>
                <td>1/71</td>
              </tr>
              <tr>
                <th scope="row">V8 QC</th>
                <td>369</td>
                <td>1/71</td>
              </tr>
              <tr>
                <th scope="row">V9 QC</th>
                <td>398</td>
                <td>1/71</td>
              </tr>
              <tr>
                <th scope="row">V10 QC</th>
                <td>417</td>
                <td>1/71</td>
              </tr>
              <tr>
                <th scope="row">V11 QC</th>
                <td>426</td>
                <td>1/71</td>
              </tr>
            </tbody>
          </table>
          <figcaption>
            V8–V11 có đối chiếu đáp án khi kiểm tra chất lượng. Kết quả này chỉ mô tả các bản nghiên cứu. Đoạn
            duy nhất đạt trọn vẹn là xe đứng yên Z39.
          </figcaption>
        </figure>
      </section>
      <BenchmarkResults />
      <section className="story-chapter" id="chapter-limitations">
        <div>
          <p className="story-label">05 · Giới hạn</p>
          <h2>Khi nào hai mốc chưa đủ?</h2>
          <p>
            Hai vị trí đầu và cuối có thể khớp với nhiều thời điểm phanh hoặc rẽ khác nhau. Khi xe bị che, hộp
            ôm sát phần nhìn thấy vẫn có thể lệch tâm hoặc bám sang xe bên cạnh.
          </p>
        </div>
        <div>
          <p>
            <strong>Dữ liệu quan sát.</strong> Trong 71 đoạn, 16 đoạn thiếu tham chiếu ở ít nhất một khung. Thêm
            16 đoạn có đủ tham chiếu nhưng thiếu hộp dự đoán. Trong các đoạn còn lại, 35 trượt hình học và 3
            trượt tiêu chí điểm.
          </p>
          <p>
            <strong>Phạm vi đánh giá.</strong> Mốc nghiên cứu lấy từ tham chiếu. Nhóm chưa đo đủ thời gian chỉnh
            sửa của người dùng để kết luận EgoFlow tiết kiệm bao nhiêu công sức so với CVAT.
          </p>
        </div>
      </section>
      <section className="story-chapter" id="chapter-conclusion">
        <div>
          <p className="story-label">06 · Kết luận</p>
          <h2>Chọn thêm mốc ở nơi xe đổi hướng</h2>
        </div>
        <div>
          <p>
            Thêm mốc cải thiện sai số tâm trong phần lớn ca dự đoán F4. Với đoạn dài, người gán nhãn vẫn cần rà
            từng khung, nhất là lúc xe phanh, vào cua hoặc xuất hiện lại sau vật cản.
          </p>
          <p>
            Hãy thử đặt hai mốc, tìm khung lệch nhất rồi chỉnh hộp ở đó. Dùng ảnh camera để kiểm tra ID khi có
            ảnh. Nếu điểm LiDAR chưa đủ để xác định hộp 3D, hãy để lại cho người duyệt.
          </p>
          <a className="home-btn home-btn-primary" href="/studio.html#/">
            Mở Studio thực hành
          </a>
        </div>
      </section>
    </article>
  );
}
