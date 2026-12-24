// The formula of the plasma, for the graphics card. It stands in the HTML itself (src/components/Early.astro), because the card needs time to prepare it.
// Each kind of drawing prepares only its own part: the whole formula takes the card four times as long.
export const KINDS = ['RIBBON', 'BETWEEN', 'WORDS', 'PICTURE'] as const;
/** RIBBON: the first screen. BETWEEN: between two parts of the page. WORDS: the blue behind the last words. PICTURE: a picture in place of the ribbon. */
export type Kind = (typeof KINDS)[number];

export const VERTEX = 'attribute vec2 a;void main(){gl_Position=vec4(a,0,1);}';
/** Needs two lines before it: which kind it is and how many pixels a point has (SCALE). */
export const FRAGMENT = /* glsl */ `
precision highp float;uniform vec2 R,C;uniform float T,N,Z,G,S;uniform vec4 Q,K;uniform vec2 L;uniform vec2 V;uniform sampler2D A,D;uniform vec2 B;uniform float W;
float h(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float v(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*f*(f*(f*6.-15.)+10.);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fb(vec2 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*v(p);p=mat2(1.6,1.2,-1.2,1.6)*p;a*=.5;}return s;}
// a ribbon seen from the side: two edges that cross each other. Thin where it turns (bright), wide where it faces us (dust), bright along both edges.
float ribbon(vec2 q,float a,float w,float ph,float tw){float e1=a*sin(q.x*w+ph),e2=a*sin(q.x*w*1.13+ph+tw),lo=min(e1,e2),hi=max(e1,e2),wd=hi-lo;
 float in_=smoothstep(-.012,.012,q.y-lo)*smoothstep(-.012,.012,hi-q.y),u=(q.y-lo)/(wd+.001);
 float body=in_*(.13/(wd+.10)+.16)*(.55+.9*pow(abs(u-.5)*2.,2.));
 float d1=abs(q.y-lo),d2=abs(q.y-hi),edge=.75*exp(-d1*34.)+.75*exp(-d2*34.)+.16*exp(-min(d1,d2)*7.);
 return body*1.5+edge*(.55+.35/(wd*4.+.5));}
float plasma(vec2 p){float t=T*.05+S;vec2 w=vec2(fb(p*.8+vec2(0,t*.6)),fb(p*.8+vec2(5.2,-t*.5)))-.5;float c=cos(L.x),s=sin(L.x);
 vec2 q=mat2(c,-s,s,c)*(p-vec2(0,L.y))+w*vec2(.5,.62);
 float x=ribbon(q,.52,1.25,t,2.2+.5*sin(t*.7));
 x+=.62*ribbon(q+vec2(.7,.18+.12*sin(q.x+t)),.36,1.7,1.9-t*1.2,1.7);
 x+=.38*ribbon(q*vec2(1.,.8)+vec2(-.4,-.30),.62,.85,4.2+t*.8,2.6);
 float dust=fb(q*vec2(3.,9.)+vec2(-t*4.,0.));return x*(.55+.95*dust)+.10*fb(p*1.6+t)*exp(-abs(q.y)*1.6);}
float light(vec2 c,vec2 r){vec2 p=(c-.5*r)/r.y*Z;float b=plasma(p)*G;vec2 e=max(vec2(0),abs(c-Q.xy-.5*Q.zw)-.5*Q.zw);e.y*=c.y>Q.y?2.6:1.;float q=smoothstep(0.,210.,length(e));b*=q*q*smoothstep(70.,190.,c.y);vec2 w=max(vec2(0),abs(c-K.xy-.5*K.zw)-.5*K.zw);b*=1.+.75*exp(-length(w)/46.);/* brighter at the edge of the window; it runs on under it, so the round corners have plasma behind them */b=1.-exp(-b*1.12);return smoothstep(.07,1.,b);}
// ---- the passages. The light grows and goes in one smooth movement: no character jumps on or off.
float cloudy(vec2 c){vec2 q=c/330.+vec2(T*.012,T*.018);return smoothstep(.24,.72,fb(q+1.3*vec2(fb(q*1.2),fb(q*1.2+9.))));}
/** How far a place is from the words, 0 on them to 1 away, with an edge that is never a box. */
float away(vec2 c,vec4 w,float reach){vec2 o=max(vec2(0),abs(c-w.xy-.5*w.zw)-.5*w.zw);return smoothstep(0.,reach,length(o)*(.75+.5*fb(c/140.)));}
float ribbonAt(vec2 c,vec2 r){return 1.-exp(-plasma((c-.5*r)/min(r.y,900.)*Z)*1.35);}
/** x: the light of a character. y: how much solid blue is behind it. */
vec2 passage(vec2 c,vec2 r){float m=ribbonAt(c,r);
 // behind the last words: the blue rises, holds, and sinks before the links
#ifdef WORDS
 float up=smoothstep(0.,max(Q.y-10.,1.),c.y),down=1.-smoothstep(Q.y+Q.w-10.,K.y-24.,c.y),d=up*down*1.75-cloudy(c)*.75,f=smoothstep(.12,.95,d);
  return vec2(mix(smoothstep(0.,.7,d)*.42,m*mix(.3,1.,away(c,Q,130.)),smoothstep(.25,.9,f)),f);
#else
 // between two parts: the ribbon of the first screen goes on, and goes out little by little; never on the words
 return vec2(min(1.,m*pow(sin(3.1416*c.y/r.y),1.4)*1.9)*away(c,Q,230.),0.);
#endif
}

void main(){vec2 px=vec2(gl_FragCoord.x,R.y-gl_FragCoord.y)/SCALE,id=floor(px/C),c=(id+.5)*C,r=R/SCALE;
 float line=1.-V.y*(.5-.5*cos(6.2832*px.y/V.x))*(.6+.8*h(vec2(floor(px.y/V.x),3.)));
 float b,fill=0.;
#ifdef RIBBON
 b=light(c,r);
#elif defined(PICTURE)
 b=texture2D(D,(id+.5)/B).r;
#else
 vec2 p=passage(c,r);b=p.x;fill=p.y;
#endif
float g=(h(id*.37)-.5)*.06;float k=floor(clamp(b+g*step(.03,b),0.,.999)*N);
 vec2 uv=(px-id*C)/C;float ink=texture2D(A,vec2((k+uv.x)/N,uv.y)).a;
 vec3 deep=vec3(.06,.17,.70),blue=vec3(.11,.306,1.),ice=vec3(.86,.91,1.);vec3 col=b<.42?mix(deep,blue,b/.42):mix(blue,ice,pow(clamp((b-.42)/.58,0.,1.),3.4));
 float al=ink*(.35+.65*smoothstep(0.,.35,b))*step(.5,k);
 col=mix(col,vec3(.84,.88,1.),W);
 vec4 dark=vec4(mix(mix(blue,col,W),col,ink)*al,al)*line;
#ifndef WORDS
 gl_FragColor=dark;
#else
 if(fill<.004){gl_FragColor=dark;return;}
 vec3 sea=mix(vec3(.035,.15,.74),blue,smoothstep(.02,.42,b)),lit=mix(sea,vec3(1.),clamp(ink*(.10+1.05*smoothstep(.10,.72,b)),0.,1.));
 gl_FragColor=mix(dark,vec4(lit*line,1.),fill);
#endif
}
`;
