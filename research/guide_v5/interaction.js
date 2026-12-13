  async _pilot(op,args={}) {
    const response=await fetch('/api/pilot',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({scene:this.sceneToken,frame:this.frameIndex,op,...args})});
    if(!response.ok)throw Error('Không thể xử lý yêu cầu thử nghiệm');
    return response.json();
  }
  _event(event){
    return this._pilot('event',{event}).catch(()=>{document.getElementById('pilot-state').textContent='Lỗi ghi phiên';return null});
  }
  async _guideNext(box,reverse) {
    const scene=this.sceneToken,i=this.frameIndex,tid=box.track_id,rev=this.sceneData.scene.revision;
    const guide=document.getElementById('next-action');
    const valid=()=>this.sceneToken===scene&&this.selectedTrackId===tid&&this.sceneData?.scene.revision===rev&&!this.draftDirty;
    this.stopPlay();
    guide.textContent='Đang kiểm các scan LiDAR…';
    try {
      this._event('guide');
      const a=await this._pilot('next',{track:tid,reverse});
      if (!valid()||this.frameIndex!==i)return;
      guide.textContent=(reverse?'Kiểm ngược · ':'')+a.reason+' ';
      if(a.r<=i){guide.append('Giữ mốc, kiểm tra thủ công.');return}
      const button=el('button',{type:'button',id:'pilot-jump',onclick:async()=>{
        if(!valid()||this.frameIndex!==i)return;
        await this.loadFrame(a.r);
        if(!valid()||this.frameIndex!==a.r||this.frameData?.frame?.frame_index!==a.r||this._frameTrackAbsence()||!a.hint||this.frameData.boxes.some(b=>b.track_id===tid))return;
        this.draftBox={...box,...a.hint,frame_index:a.r,source:'preview',method_used:'v5',source_anchors:[i],visibility:'full',isNew:false};
        this.draftDirty=true;this._applyFrameDisplayFilters();this._renderInspector();this._renderTimeline();
        document.getElementById('next-action').textContent='Nháp LiDAR · Kiểm ID, hướng, đáy và mức che trước khi nhấn K. Hoàn nguyên để bỏ.';
        this._event('open');
      }},(a.r===i+1?'Kiểm ':'Thử mốc ')+'F'+a.r+' (+'+(a.r-i)+' · '+a.elapsed.toFixed(2)+' s)');
      guide.append(button);
    }catch(e){if(valid()&&this.frameIndex===i)guide.textContent=e.message}
  }
  async _safeFit(box) {
    const scene=this.sceneToken,i=this.frameIndex,info=document.getElementById('fit-info');
    this._event('fit');
    const stamp=()=>JSON.stringify([this.sceneToken,this.frameIndex,this._selectedFrameBox(),this.draftDirty]);
    const beforeStamp=stamp();
    try{
      const a=await this._pilot('fit',{cat:box.nuscenes_category,geometry:{center_xyz:box.center_lidar_xyz,size_wlh:box.size_wlh,rotation_wxyz:box.rotation_lidar_wxyz}});
      if(stamp()!==beforeStamp||this.savingBox)return;
      if(!a.center_lidar_xyz){info.textContent=a.reason;return}
      const before={box,draft:this.draftBox,dirty:this.draftDirty};
      this.draftBox={...box,...a};this.draftDirty=true;this._applyFrameDisplayFilters();this._populateInspectorFields(this.draftBox);this._renderDraftStatus();
      this.fitCompare={before,after:this.draftBox,showBefore:false};
      const compare=document.getElementById('btn-compare-fit');
      compare.hidden=false;compare.textContent='Xem trước khi fit';
      info.textContent='Nháp · Dịch '+a.shift.toFixed(2)+' m · Kiểm tra rồi bấm K';
    }catch(e){if(scene===this.sceneToken&&this.frameIndex===i)info.textContent=e.message}
  }
