// Schmiede-Shader (#2755): der neue Rahmen entsteht von unten nach oben. Über der Front glüht der alte Rahmen aus, an
// der Front liegt eine glühende Kante in Rangfarbe (nur auf der Fläche der Rahmen), darunter kühlt das neue Metall von
// Weißglut auf seine Farbe ab. WebGL 1, ein Vollbild-Viereck, zwei Texturen. Nur LoewenSchmiede.jsx lädt diese Datei.
import { hexToRgb } from "@/lib/loewenSchmiede";

const VS = "attribute vec2 p; varying vec2 uv; void main(){ uv = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }";
const FS = `precision mediump float; varying vec2 uv;
uniform sampler2D uOld, uNew; uniform float uP, uT; uniform vec3 uC;
float h(vec2 q){ return fract(sin(dot(q, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 q){ vec2 i = floor(q), f = fract(q); f = f*f*(3.-2.*f);
  return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
void main(){
  vec2 t = vec2(uv.x, 1. - uv.y);
  vec4 o = texture2D(uOld, t), w = texture2D(uNew, t);
  float y = uv.y;
  float wob = (n(vec2(uv.x * 9., uT * 1.7)) - .5) * .09 + (n(uv * 26.) - .5) * .035;
  float front = mix(-.08, 1.08, uP) + wob;
  float made = 1. - smoothstep(front - .012, front + .012, y);
  float edge = exp(-abs(y - front) * 46.);
  float heat = smoothstep(front - .22, front, y) * made;
  vec3 hot = mix(uC, vec3(1., .97, .9), .55);
  vec3 nw = mix(w.rgb, hot, heat * .75);
  float near = 1. - smoothstep(front, front + .3, y);
  vec3 ol = o.rgb * (1. - .55 * near) + uC * .35 * near * o.a;
  float a = mix(o.a * (1. - smoothstep(.9, 1., uP)), w.a, made);
  vec3 c = mix(ol, nw, made);
  float ea = edge * max(o.a, w.a);
  c += uC * ea * 1.6 + vec3(1.) * ea * ea * .6;
  gl_FragColor = vec4(c * max(a, ea), max(a, ea));
}`;

/**
 * Shader auf `canvas` aufsetzen. `oldImg` und `newImg` sind schon auf dieselbe Fläche gezeichnet (Leinwand oder Bild).
 * Gibt `{ draw(progress, seconds), done() }` zurück oder null, wenn es kein WebGL gibt. Fehler beim Kompilieren werfen -
 * die Bühne fällt dann auf den CSS-Wechsel zurück.
 */
export function createForge(canvas, oldImg, newImg, color) {
  const gl = canvas.getContext("webgl", { premultipliedAlpha: true, alpha: true, antialias: false });
  if (!gl) return null;
  const shader = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) || "Shader");
    return s;
  };
  const program = gl.createProgram();
  gl.attachShader(program, shader(gl.VERTEX_SHADER, VS));
  gl.attachShader(program, shader(gl.FRAGMENT_SHADER, FS));
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error("Shader-Programm");
  gl.useProgram(program);
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(program, "p");
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const texture = (img, unit) => {
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  };
  texture(oldImg, 0);
  texture(newImg, 1);
  gl.uniform1i(gl.getUniformLocation(program, "uOld"), 0);
  gl.uniform1i(gl.getUniformLocation(program, "uNew"), 1);
  gl.uniform3f(gl.getUniformLocation(program, "uC"), ...hexToRgb(color));
  const uP = gl.getUniformLocation(program, "uP");
  const uT = gl.getUniformLocation(program, "uT");
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  let lost = false;
  const draw = (progress, seconds) => {
    if (lost) return;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform1f(uP, progress);
    gl.uniform1f(uT, seconds);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  };
  // Vorwärmen: einmal unsichtbar zeichnen, damit Shader und Texturen beim Höhepunkt schon auf der Grafikkarte liegen.
  draw(0, 0);
  gl.finish();
  const done = () => {
    if (lost) return;
    lost = true;
    gl.getExtension("WEBGL_lose_context")?.loseContext();
  };
  return { draw, done };
}
