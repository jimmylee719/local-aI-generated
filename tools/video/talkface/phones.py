"""台詞＋配音 → 每個音的時間。espeak 念一次（它知道每個音的時間），再用 DTW 對到真正的配音上。
用法：~/ai-studio/sfx-env/bin/python phones.py 工作.json 輸出.json；工作＝[{"id":..,"wav":..,"en":英文台詞}]。55 句約 3 秒，不用排隊"""
import ctypes as C,json,sys,re,numpy as np,librosa
L=C.CDLL("/opt/homebrew/lib/libespeak-ng.dylib")
class EV(C.Structure):
    class U(C.Union): _fields_=[("number",C.c_int),("name",C.c_char_p),("string",C.c_char*8)]
    _fields_=[("type",C.c_int),("uid",C.c_uint),("text_position",C.c_int),("length",C.c_int),("audio_position",C.c_int),("sample",C.c_int),("user_data",C.c_void_p),("id",U)]
CB=C.CFUNCTYPE(C.c_int,C.POINTER(C.c_short),C.c_int,C.POINTER(EV))
buf=[];ev=[]
def cb(w,n,e):
    if w and n>0: buf.append(np.ctypeslib.as_array(w,(n,)).copy())
    i=0
    while e[i].type:
        if e[i].type in(1,7): ev.append((e[i].type,e[i].audio_position/1000,bytes(e[i].id.string).split(b"\0")[0].decode("utf8","ignore") if e[i].type==7 else e[i].text_position))
        i+=1
    return 0
_cb=CB(cb); SR0=L.espeak_Initialize(2,0,None,1|2); L.espeak_SetSynthCallback(_cb); L.espeak_SetVoiceByName(b"en-gb")
L.espeak_SetParameter(1,135,0)
def feat(y,sr):
    y=librosa.resample(y.astype(np.float32),orig_sr=sr,target_sr=16000) if sr!=16000 else y.astype(np.float32)
    y=y/(np.abs(y).max()+1e-6); m=librosa.feature.mfcc(y=y,sr=16000,n_mfcc=14,n_fft=400,hop_length=160,n_mels=40)
    e=librosa.feature.rms(y=y,frame_length=400,hop_length=160)[0]; e=np.clip(20*np.log10(e+1e-5),-50,0)
    m=m[1:]; v=e>-38; m=(m-m[:,v].mean(1,keepdims=True))/(m[:,v].std(1,keepdims=True)+1e-6); m=np.where(v,m,0)
    return np.vstack([m,(e+25)/12*2.5,librosa.feature.delta(m)*1.0]),e
out={}
for j in json.load(open(sys.argv[1])):
    buf.clear();ev.clear(); s=j["en"].encode(); L.espeak_Synth(s,len(s)+1,0,1,0,1,None,None); L.espeak_Synchronize()
    A,_=feat(np.concatenate(buf)/32768,SR0); y,sr=librosa.load(j["wav"],sr=None); B,eb=feat(y,sr)
    D,wp=librosa.sequence.dtw(A,B,metric="euclidean",step_sizes_sigma=np.array([[1,1],[1,2],[2,1],[1,3],[3,1]]),weights_mul=np.array([1,1.2,1.2,1.5,1.5])) if .36<A.shape[1]/B.shape[1]<2.8 else librosa.sequence.dtw(A,B)
    wp=wp[::-1]; ua,ix=np.unique(wp[:,0],return_index=True); mp=lambda t:float(np.interp(t*100,ua,wp[ix,1]))/100
    P=[(mp(t),p) for k,t,p in ev if k==7]; n=len(y)/sr; R=[]
    for i,(t,p) in enumerate(P):
        R.append([round(t,3),round(P[i+1][0] if i+1<len(P) else n,3),p])
    out[j["id"]]={"ph":R,"dur":n,"db":[round(float(v),1) for v in eb]}
json.dump(out,open(sys.argv[2],"w"),ensure_ascii=False); print({k:[(a,p) for a,b,p in v["ph"]] for k,v in list(out.items())[:2]})
