from pathlib import Path
def patch(file,x,y):
 p=Path('studio/n1_02b')/file
 s=(Path('../A/n1_02b')/file).read_text()
 assert s.count(x)==1
 p.write_text(s.replace(x,y+x))
patch('server.py','        if segs == ["api", "ingest", "sample"]:', '''        if segs == ["api", "pilot"]:
            from bridge import call
            self._send_json(HTTPStatus.OK,call(svc,self._read_json_body()))
            return

''')
patch('service.py','        extrapolated = compute_bounded_extrapolation(frames, tboxes, absences, end_frame=extrapolation_end)', '''        if scene.scene_token.startswith("v5-") and to_upsert:
            from bridge import draft
            to_upsert=draft(scene,frames,tboxes,to_upsert,to_delete)
''')
p=Path('studio/n1_02b/web/js/studio.js')
s=Path('../A/n1_02b/web/js/studio.js').read_text()
s=s.replace('  async _suggestReview(box) {',Path('interaction.js').read_text()+'\n  async _suggestReview(box) {')
s=s.replace('      guide.append(" ", el("button", {','''      if(this.sceneToken.startsWith("v5-")){
        guide.append(" ",el("button",{type:"button",id:"pilot-next",onclick:()=>this._guideNext(box,false)},"Mốc tiếp theo")," ",el("button",{type:"button",id:"pilot-back",onclick:()=>this._guideNext(box,true)},"Kiểm ngược V5"));
      }
      guide.append(" ", el("button", {''')
s=s.replace('    const fit=fitLidarBox','    if(!groundOnly&&this.sceneToken.startsWith("v5-"))return this._safeFit(box);\n    const fit=fitLidarBox')
s=s.replace('    this.frameIndex = 0;\n    this.selectedTrackId = null;\n    this.classFilter = "all";\n    this._populateClassSelect();','''    this.frameIndex = [12,20,10,21,0,14,19,13][Number(sceneToken.slice(-2))-1]??0;
    document.getElementById("enable-short-tail").checked=false;
    const timer=document.getElementById("pilot-state");
    timer.textContent="Đo phiên";
    timer.onclick=async()=>{
      if(this.draftDirty||this.savingBox)return alert("Xử lý nháp trước khi đo.");
      let start=timer.textContent!=="Kết thúc đo";
      timer.disabled=true;
      if(await this._event(start?"start":"finish"))timer.textContent=start?"Kết thúc đo":"Đã ghi phiên";
      timer.disabled=false;
    };
    this.selectedTrackId = null;
    this.classFilter = "all";
    this._populateClassSelect();''')
s=s.replace('      this.selectedTrackId = res.box.track_id;', '''      this._event(this.frameData?.boxes?.some(b=>b.track_id===res.box.track_id&&b.source==='keyframe')?'edit':'save');
      this.selectedTrackId = res.box.track_id;''')
s=s.replace('      const res = await api.undo(this.sceneToken, this.sceneData.scene.revision);','      const res = await api.undo(this.sceneToken, this.sceneData.scene.revision); this._event("undo");')
s=s.replace('    if (this.supportCount === 0 && !window.confirm("Không có điểm LiDAR trong hộp. Đã đối chiếu ảnh và khung lân cận để xác nhận vị trí?")) return;', '    if (!this.supportCount) {document.getElementById("next-action").textContent="Thiếu điểm LiDAR. Không lưu.";return;}')
p.write_text(s)
p=Path('studio/n1_02b/web/studio.html')
s=Path('../A/n1_02b/web/studio.html').read_text().replace('<div id="studio-workflow-actions"', '<div id="studio-workflow-actions"')
s=s.replace('<strong id="studio-scene-name"','<button type="button" class="btn btn-xs" id="pilot-state">Đo phiên</button><strong id="studio-scene-name"')
p.write_text(s)
