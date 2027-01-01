// Averages the passes, adds soft bloom and the film's colour look. Each pass may be softened a little to hide the gaps between lens positions.
import * as T from 'three'
const VERT = 'out vec2 uv0;void main(){uv0=position.xy*.5+.5;gl_Position=vec4(position.xy,0,1);}', HEAD = 'precision highp float;precision highp sampler3D;in vec2 uv0;out vec4 o;float h(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}'
export function finishing(R, W, H, lut) {
  const flat = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1), tri = new T.BufferGeometry(); tri.setAttribute('position', new T.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3))
  const val = value => ({ value }), sheet = (frag, uniforms, o) => { const s = new T.Scene(), m = new T.Mesh(tri, new T.ShaderMaterial({ glslVersion: T.GLSL3, uniforms, vertexShader: VERT, fragmentShader: HEAD + frag, depthTest: false, depthWrite: false, ...o })); m.frustumCulled = false; s.add(m); return [s, uniforms] }
  const target = (w, h, type, o = {}) => new T.WebGLRenderTarget(w, h, { type, depthBuffer: false, minFilter: T.LinearFilter, magFilter: T.LinearFilter, ...o }), near = { minFilter: T.NearestFilter, magFilter: T.NearestFilter }
  const passRT = target(W, H, T.HalfFloatType, { depthBuffer: true, depthTexture: new T.DepthTexture(W, H, T.FloatType) }), sumRT = target(W, H, T.FloatType, near), pair = () => [4, 16].map(k => target(W / k | 0, H / k | 0, T.HalfFloatType)), A = pair(), B = pair()
  const [sum, sumU] = sheet(`uniform sampler2D t,d;uniform float k,seed;uniform vec3 lens;uniform vec2 range;float far(vec2 u){float z=texture(d,u).r*2.-1.;return 2.*range.x*range.y/(range.y+range.x-z*(range.y-range.x));}
   void main(){vec3 s=texture(t,uv0).rgb;if(lens.z>.5){float z=far(uv0),c=min(lens.x*abs(1./lens.y-1./z),lens.z);if(c>.7){float a=h(gl_FragCoord.xy+seed*7.7)*6.2832,w=0.;vec3 q=vec3(0);for(int i=0;i<16;i++){float r=c*sqrt((float(i)+.5)/16.),e=a+float(i)*2.39996;vec2 u=uv0+r*vec2(cos(e),sin(e))/vec2(${W}.,${H}.);float zz=far(u),g=max(clamp(lens.x*abs(1./lens.y-1./zz)-r+1.5,0.,1.),.001);q+=min(texture(t,u).rgb,30.)*g;w+=g;}s=q/w;}}
    o=vec4(min(s,vec3(12.))*k,1);}`, { t: val(passRT.texture), d: val(passRT.depthTexture), k: val(1), seed: val(0), lens: val(new T.Vector3()), range: val(new T.Vector2(.02, 40)) }, { transparent: true, blending: T.CustomBlending, blendSrc: T.OneFactor, blendDst: T.OneFactor })
  const [down, downU] = sheet('uniform sampler2D t;uniform vec2 e;void main(){vec3 c=vec3(0);for(int y=0;y<4;y++)for(int x=0;x<4;x++){vec3 s=texture(t,uv0+e*(vec2(x,y)-1.5)).rgb;c+=s/(1.+dot(s,vec3(.05)));}o=vec4(c/16.,1);}', { t: val(null), e: val(new T.Vector2()) })
  const [blur, blurU] = sheet('uniform sampler2D t;uniform vec2 e;void main(){vec3 c=vec3(0);float w=0.;for(int i=-9;i<=9;i++){float k=exp(-float(i*i)/32.);c+=texture(t,uv0+e*float(i)).rgb*k;w+=k;}o=vec4(c/w,1);}', { t: val(null), e: val(new T.Vector2()) })
  const [final, U] = sheet(`uniform sampler2D t,g0,g1;uniform sampler3D lut;uniform float bloom,exposure,vignette;uniform vec3 tint;void main(){vec3 c=mix(texture(t,uv0).rgb,texture(g0,uv0).rgb*.55+texture(g1,uv0).rgb*.45,bloom);vec2 d=(uv0-.5)*vec2(.75,1.);c*=exposure*tint*(1.-vignette*dot(d,d));
   c=clamp((log2(max(c,1e-6))+12.)/17.,0.,1.);c=texture(lut,(c*63.+.5)/64.).rgb;o=vec4(c+(h(gl_FragCoord.xy)-.5)/255.,1);}`, { t: val(sumRT.texture), g0: val(A[0].texture), g1: val(A[1].texture), lut: val(lut), bloom: val(.05), exposure: val(1), vignette: val(0), tint: val(new T.Vector3(1, 1, 1)) })
  const to = (rt, s) => { R.setRenderTarget(rt); R.render(s, flat) }, soften = k => { const a = A[k], b = B[k]; blurU.t.value = a.texture; blurU.e.value.set(1 / a.width, 0); to(b, blur); blurU.t.value = b.texture; blurU.e.value.set(0, 1 / a.height); to(a, blur) }
  const S = { begin: null }
  return {
    passRT, U,
    begin() { R.setRenderTarget(sumRT); R.setClearColor(0, 0); R.clear(); S.bloom = S.ex = S.w = 0; S.tint = [0, 0, 0] },
    /** share: weight of this pass. reach: blur in pixels per 1/metre away from focus. */
    add(share, reach, focus, max, cam, seed, look) { sumU.k.value = share; sumU.seed.value = seed; sumU.lens.value.set(reach, focus, max); sumU.range.value.set(cam.near, cam.far); to(sumRT, sum); const x = look.exposure ?? 1, t = look.tint || [1, 1, 1]; S.w += share; S.ex += share * x; S.bloom += share * (look.bloom ?? .05); S.tint = S.tint.map((a, i) => a + share * t[i]) },
    end() {
      downU.t.value = sumRT.texture; downU.e.value.set(1 / W, 1 / H); to(A[0], down); downU.t.value = A[0].texture; downU.e.value.set(1 / A[0].width, 1 / A[0].height); to(A[1], down); soften(0); soften(1)
      U.bloom.value = S.bloom / S.w; U.exposure.value = S.ex / S.w; U.tint.value.set(...S.tint.map(x => x / S.w)); to(null, final)
    },
  }
}
