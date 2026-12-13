s=open('prev.py').read().replace('from motion import forecast,refine','''from motion import forecast,refine,history
def nearby(idx,base):
 f=sc['frames'][idx]
 p,tree=scan(str(DATA/f['path']),tuple((tuple(f[z]['rotation']),tuple(f[z]['translation'])) for z in ['calib','ego']))
 return p[tree.query_ball_point(base[0][:2],15)]
past={}
''')
s=s.replace("  score(task,l,r,i,base,'damped')","""  score(task,l,r,i,base,'damped')
  if task=='Studio':
   if (id,l,r) not in past:
    recent=None
    if r-l>1:
     z=compute_track_interpolation(fr,[bx[l],bx[r]],curve_mode='auto')[0][-1]
     assert z.frame_index==r-1
     fit,why=refine(tup(z),nearby(r-1,tup(z)),cat)
     if why=='scan':recent=fit
    past[id,l,r]=recent
   look=history(tup(bx[l]),tup(bx[r]),ts(r)-ts(l),ts(i)-ts(r),cat,past[id,l,r],ts(r)-ts(r-1))
   score('History',l,r,i,look,'past_only')
""")
s=s.replace("for mode in ['I'","for mode in ['I'")
open('bench.py','w').write(s)
