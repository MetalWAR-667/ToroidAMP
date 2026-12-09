// ToroidAMP Official GPU Visualizer: Mandelbrot Rebellion (GPU)
//
// Musical Thesis:
// An infinite deep-zoom Mandelbrot fractal dives continuously through four
// classic complex-plane landmarks (Seahorse Valley, Double Spiral, Mini-Brot
// Needle, Lightning Tendrils). Bass pulses zoom & interior orbit-trap glow,
// mids rotate the complex plane and shift the iridescent palette, treble
// ignites the fractal coastline via analytical distance estimation, and
// rotating neon quotes on rebellion & freedom (Wilde, Camus, Sartre,
// Nietzsche) float across the lower horizon.
//
// [param:float] u_zoomSpeed: Zoom Speed = 1.0 (0.1 .. 2.5)
// [param:float] u_glow: Boundary Glow = 1.25 (0.3 .. 2.5)
// [param:float] u_colorCycle: Palette Drift = 1.0 (0.0 .. 3.0)
// [param:float] u_quoteAlpha: Quote Visibility = 1.0 (0.0 .. 1.5)
// [param:color] u_colorA: Deep Electric = #00E5FF
// [param:color] u_colorB: Rebel Magenta = #FF1E8E
// [param:color] u_colorC: Solar Gold = #FFD447

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

vec3 rebelPalette(float t) {
    float w0 = 0.5 + 0.5 * cos(TAU * (t + 0.00));
    float w1 = 0.5 + 0.5 * cos(TAU * (t + 0.33));
    float w2 = 0.5 + 0.5 * cos(TAU * (t + 0.67));
    vec3 col = u_colorA * w0 + u_colorB * w1 + u_colorC * w2;
    return col / max(w0 + w1 + w2, 0.001);
}

// ------------------------------------------------------------------
// Procedural 5x7 Neon Font (A-Z, space, comma, hyphen)
// Character codes: 0=' ', 1..26='A'..'Z', 27=',', 28='-'
// ------------------------------------------------------------------
int glyphRow(int ch, int r) {
    if (ch == 1)  { return (r==0)?14:(r==3)?31:17; }                                   // A
    if (ch == 2)  { return (r==0||r==3||r==6)?30:17; }                                 // B
    if (ch == 3)  { return (r==0||r==6)?14:(r==1||r==5)?17:16; }                       // C
    if (ch == 4)  { return (r==0||r==6)?30:17; }                                       // D
    if (ch == 5)  { return (r==0||r==6)?31:(r==3)?30:16; }                             // E
    if (ch == 6)  { return (r==0)?31:(r==3)?30:16; }                                   // F
    if (ch == 7)  { return (r==0||r==6)?14:(r==1)?16:(r==3)?19:(r==4||r==5)?17:16; }   // G
    if (ch == 8)  { return (r==3)?31:17; }                                             // H
    if (ch == 9)  { return (r==0||r==6)?31:4; }                                        // I
    if (ch == 10) { return (r==0)?31:(r==5)?17:(r==6)?14:2; }                          // J
    if (ch == 11) { return (r==0||r==6)?17:(r==1||r==5)?18:(r==2||r==4)?20:24; }       // K
    if (ch == 12) { return (r==6)?31:16; }                                             // L
    if (ch == 13) { return (r==1)?27:(r==2)?21:17; }                                   // M
    if (ch == 14) { return (r==1)?25:(r==2)?21:(r==3)?19:17; }                         // N
    if (ch == 15) { return (r==0||r==6)?14:17; }                                       // O
    if (ch == 16) { return (r==0||r==3)?30:(r==1||r==2)?17:16; }                       // P
    if (ch == 17) { return (r==0)?14:(r==5)?19:(r==6)?13:17; }                         // Q
    if (ch == 18) { return (r==0||r==3)?30:(r==4)?20:(r==5)?18:17; }                   // R
    if (ch == 19) { return (r==0)?15:(r==1||r==2)?16:(r==3)?14:(r==6)?30:1; }          // S
    if (ch == 20) { return (r==0)?31:4; }                                              // T
    if (ch == 21) { return (r==6)?14:17; }                                             // U
    if (ch == 22) { return (r==5)?10:(r==6)?4:17; }                                    // V
    if (ch == 23) { return (r==3||r==4)?21:(r==5)?27:17; }                             // W
    if (ch == 24) { return (r==0||r==6)?17:(r==1||r==5)?10:(r==2||r==4)?10:4; }        // X
    if (ch == 25) { return (r==0||r==1)?17:(r==2)?10:4; }                              // Y
    if (ch == 26) { return (r==0||r==6)?31:(r==1)?2:(r==2)?4:(r==3)?8:(r==4)?16:16; }  // Z
    if (ch == 27) { return (r==4||r==5)?4:(r==6)?8:0; }                                // ,
    if (ch == 28) { return (r==3)?14:0; }                                              // -
    return 0;
}

// Quote 0: "DISOBEDIENCE IS ORIGINAL VIRTUE" / "- OSCAR WILDE"
const int Q0_L1[31] = int[31](4,9,19,15,2,5,4,9,5,14,3,5,0,9,19,0,15,18,9,7,9,14,1,12,0,22,9,18,20,21,5);
const int Q0_L2[13] = int[13](28,0,15,19,3,1,18,0,23,9,12,4,5);

// Quote 1: "I REBEL, THEREFORE WE EXIST" / "- ALBERT CAMUS"
const int Q1_L1[27] = int[27](9,0,18,5,2,5,12,27,0,20,8,5,18,5,6,15,18,5,0,23,5,0,5,24,9,19,20);
const int Q1_L2[14] = int[14](28,0,1,12,2,5,18,20,0,3,1,13,21,19);

// Quote 2: "WE ARE CONDEMNED TO BE FREE" / "- JEAN-PAUL SARTRE"
const int Q2_L1[27] = int[27](23,5,0,1,18,5,0,3,15,14,4,5,13,14,5,4,0,20,15,0,2,5,0,6,18,5,5);
const int Q2_L2[18] = int[18](28,0,10,5,1,14,28,16,1,21,12,0,19,1,18,20,18,5);

// Quote 3: "MUST HAVE CHAOS TO BIRTH A STAR" / "- NIETZSCHE"
const int Q3_L1[31] = int[31](13,21,19,20,0,8,1,22,5,0,3,8,1,15,19,0,20,15,0,2,9,18,20,8,0,1,0,19,20,1,18);
const int Q3_L2[11] = int[11](28,0,14,9,5,20,26,19,3,8,5);

int getQuoteChar(int qId, int line, int idx) {
    if (qId == 0) {
        if (line == 0) return (idx >= 0 && idx < 31) ? Q0_L1[idx] : 0;
        return (idx >= 0 && idx < 13) ? Q0_L2[idx] : 0;
    } else if (qId == 1) {
        if (line == 0) return (idx >= 0 && idx < 27) ? Q1_L1[idx] : 0;
        return (idx >= 0 && idx < 14) ? Q1_L2[idx] : 0;
    } else if (qId == 2) {
        if (line == 0) return (idx >= 0 && idx < 27) ? Q2_L1[idx] : 0;
        return (idx >= 0 && idx < 18) ? Q2_L2[idx] : 0;
    } else {
        if (line == 0) return (idx >= 0 && idx < 31) ? Q3_L1[idx] : 0;
        return (idx >= 0 && idx < 11) ? Q3_L2[idx] : 0;
    }
}

int getQuoteLen(int qId, int line) {
    if (qId == 0) return (line == 0) ? 31 : 13;
    if (qId == 1) return (line == 0) ? 27 : 14;
    if (qId == 2) return (line == 0) ? 27 : 18;
    return (line == 0) ? 31 : 11;
}

vec2 sampleQuoteLine(vec2 p, int qId, int line, float charH) {
    int nChars = getQuoteLen(qId, line);
    float cellW = charH * 0.70;
    float totalW = float(nChars) * cellW;
    vec2 lp = vec2(p.x + totalW * 0.5, charH * 0.5 - p.y);
    if (lp.x < -cellW || lp.x > totalW + cellW || lp.y < -charH * 0.5 || lp.y > charH * 1.5) {
        return vec2(0.0);
    }

    float cx = lp.x / cellW;
    int idx = int(floor(cx));
    float fx = fract(cx);
    float fy = lp.y / charH;

    float core = 0.0;
    if (idx >= 0 && idx < nChars && fy >= 0.0 && fy < 1.0 && fx < 0.80) {
        int colIdx = int(floor(fx / 0.80 * 5.0));
        int rowIdx = int(floor(fy * 7.0));
        int ch = getQuoteChar(qId, line, idx);
        int bit = (glyphRow(ch, rowIdx) >> (4 - colIdx)) & 1;
        if (bit == 1) {
            vec2 sub = fract(vec2(fx / 0.80 * 5.0, fy * 7.0)) - 0.5;
            core = smoothstep(0.64, 0.34, length(sub));
        }
    }

    float glow = core;
    vec2 off = vec2(cellW * 0.14, charH * 0.10);
    for (int k = 0; k < 4; k++) {
        vec2 dp = (k == 0) ? vec2(off.x, 0.0) :
                  (k == 1) ? vec2(-off.x, 0.0) :
                  (k == 2) ? vec2(0.0, off.y) : vec2(0.0, -off.y);
        vec2 q = lp + dp;
        float qcx = q.x / cellW;
        int qidx = int(floor(qcx));
        float qfx = fract(qcx);
        float qfy = q.y / charH;
        if (qidx >= 0 && qidx < nChars && qfy >= 0.0 && qfy < 1.0 && qfx < 0.80) {
            int qc = int(floor(qfx / 0.80 * 5.0));
            int qr = int(floor(qfy * 7.0));
            int qm = glyphRow(getQuoteChar(qId, line, qidx), qr);
            glow += float((qm >> (4 - qc)) & 1) * 0.35;
        }
    }
    return vec2(core, clamp(glow, 0.0, 1.5));
}

// ------------------------------------------------------------------
// Mandelbrot evaluation with smooth escape + analytical DE + orbit trap
// ------------------------------------------------------------------
vec3 evalMandelbrot(vec2 c, float bass, float mids, float treble, float rms, float pulse, float t) {
    vec2 z = vec2(0.0);
    vec2 dz = vec2(0.0);
    float trapOrigin = 1e6;
    float trapCross = 1e6;
    const int MAX_ITER = 112;

    float iter = 0.0;
    bool escaped = false;
    for (int i = 0; i < MAX_ITER; i++) {
        // dz = 2*z*dz + 1 (analytical derivative for razor-sharp coastline DE)
        dz = 2.0 * vec2(z.x * dz.x - z.y * dz.y, z.x * dz.y + z.y * dz.x) + vec2(1.0, 0.0);
        // z = z^2 + c
        z = vec2(z.x * z.x - z.y * z.y, 2.0 * z.x * z.y) + c;

        float r2 = dot(z, z);
        trapOrigin = min(trapOrigin, r2);
        trapCross = min(trapCross, min(abs(z.x), abs(z.y)));

        if (r2 > 256.0) {
            // Smooth continuous iteration count (zero banding)
            float log_zn = 0.5 * log(r2);
            float nu = log(log_zn / log(2.0)) / log(2.0);
            iter = float(i) + 1.0 - nu;
            escaped = true;
            break;
        }
    }

    if (!escaped) {
        // Interior abyss with subtle glowing orbit-trap veins pulsing to bass
        float vein = exp(-trapCross * 10.0) * (0.20 + 0.55 * bass + 0.30 * pulse);
        float core = exp(-trapOrigin * 4.5) * (0.12 + 0.35 * rms);
        vec3 innerCol = mix(u_colorA, u_colorB, 0.5 + 0.5 * sin(t * 0.4 + trapOrigin * 6.0));
        return vec3(0.012, 0.008, 0.025) + innerCol * (vein + core) * u_glow;
    }

    // Distance estimator to the fractal boundary
    float r = sqrt(dot(z, z));
    float dr = max(length(dz), 1e-6);
    float distEst = 0.5 * r * log(r) / dr;

    // Vivid demoscene smooth coloring
    float phase = iter * 0.045 + t * 0.08 * u_colorCycle + mids * 0.35;
    vec3 baseCol = rebelPalette(phase);

    // Orbit-trap electric filaments along the spiral arms
    float filament = exp(-trapCross * 8.5) * (0.35 + 0.85 * treble + 0.45 * pulse);
    vec3 filCol = mix(u_colorC, vec3(1.0), 0.35);

    // Analytical boundary neon glow (crackles on treble & beat!)
    float edgeGlow = clamp(pow(1.0 / max(distEst * 900.0 + 1.0, 1.0), 0.42), 0.0, 1.0);
    float edgeHot = exp(-distEst * 2600.0);

    float brightness = (0.48 + 0.52 * rms + 0.25 * pulse) * u_glow;
    vec3 col = baseCol * (0.55 + 0.55 * sin(iter * 0.22 - t * 1.4)) * brightness;
    col += baseCol * edgeGlow * (0.65 + 0.85 * treble + 0.45 * bass) * u_glow;
    col += vec3(1.0, 0.96, 1.0) * edgeHot * (0.55 + 0.85 * treble + 0.6 * pulse);
    col += filCol * filament * 0.55;

    return col;
}

void main() {
    vec2 res = max(u_resolution, vec2(1.0));
    vec2 uv = gl_FragCoord.xy / res;
    float aspect = res.x / res.y;
    vec2 p = (uv - 0.5) * vec2(aspect, 1.0) * 2.0;

    float rms    = clamp(taRms, 0.0, 1.0);
    float bass   = clamp(taBass, 0.0, 1.0);
    float mids   = clamp(taMids, 0.0, 1.0);
    float treble = clamp(taTreble, 0.0, 1.0);
    float pulse  = clamp(taBeatPulse, 0.0, 1.5);

    // Cycle smoothly through 4 iconic Mandelbrot landmarks (stays inside float32 precision!)
    float cycleDur = 14.0 / max(u_zoomSpeed, 0.15);
    float totalPhase = u_time / cycleDur;
    int targetIdx = int(mod(floor(totalPhase), 4.0));
    float localT = fract(totalPhase);

    // Smooth ease-in-out fade across landmark transitions so resets never pop
    float transitionFade = smoothstep(0.0, 0.08, localT) * smoothstep(1.0, 0.90, localT);

    vec2 target = vec2(-0.743643887, 0.131825904); // Seahorse Valley
    if (targetIdx == 1) target = vec2(-0.745300, 0.112700); // Double Spiral
    else if (targetIdx == 2) target = vec2(-1.749759, 0.000000); // Mini-Brot Needle
    else if (targetIdx == 3) target = vec2(-0.101096, 0.956286); // Lightning Tendrils

    // Exponential zoom dive (bounded safely at ~2.5e-5 for crisp float32 accuracy)
    float zoomPow = mix(0.15, 10.6, localT);
    float zoom = pow(2.0, zoomPow) * (1.0 + bass * 0.12 + pulse * 0.06);

    // Complex plane rotation driven by time + mids
    float angle = u_time * (0.09 + mids * 0.14) * u_zoomSpeed + float(targetIdx) * 1.1;
    vec2 pr = rot2(angle) * p;

    // Subtle spectral ripple on strong beats
    float rLen = length(p);
    pr *= 1.0 + sin(rLen * 12.0 - u_time * 6.0) * 0.012 * pulse;

    vec2 c = target + pr / zoom;
    vec3 col = evalMandelbrot(c, bass, mids, treble, rms, pulse, u_time);
    col *= (0.18 + 0.82 * transitionFade);

    // ------------------------------------------------------------------
    // Rotating Neon Quotes on Rebellion & Freedom (lower horizon)
    // ------------------------------------------------------------------
    if (u_quoteAlpha > 0.01) {
        float qDur = 9.5;
        float qPhase = u_time / qDur;
        int qId = int(mod(floor(qPhase), 4.0));
        float qLocal = fract(qPhase);
        float qFade = smoothstep(0.0, 0.12, qLocal) * smoothstep(1.0, 0.86, qLocal) * u_quoteAlpha;

        if (qFade > 0.005) {
            // Scale text cleanly to fit both compact NORMAL and wide RETINA MELT
            float maxLineW = aspect * 1.82;
            float charH1 = min(0.082, maxLineW / (31.0 * 0.70));
            float charH2 = charH1 * 0.76;

            vec2 tp1 = p - vec2(0.0, -0.73);
            vec2 tp2 = p - vec2(0.0, -0.845);
            tp1.y += sin(tp1.x * 7.0 - u_time * 3.0) * 0.005 * (0.25 + pulse);

            vec2 t1 = sampleQuoteLine(tp1, qId, 0, charH1);
            vec2 t2 = sampleQuoteLine(tp2, qId, 1, charH2);

            float anyGlow = max(t1.y, t2.y);
            if (anyGlow > 0.001) {
                // Soft dark scrim behind text so quotes stay razor-legible over bright fractal arms
                col *= mix(1.0, 0.30, clamp(anyGlow * 0.75 * qFade, 0.0, 0.75));
                vec3 neon1 = rebelPalette(tp1.x * 0.35 + u_time * 0.14);
                vec3 neon2 = mix(u_colorC, u_colorA, 0.5);
                float boost = (0.85 + 0.55 * pulse + 0.35 * rms) * qFade;

                col += neon1 * t1.y * 0.90 * boost;
                col += vec3(1.0, 0.98, 1.0) * t1.x * (1.15 + 0.35 * pulse) * qFade;

                col += neon2 * t2.y * 0.85 * boost;
                col += vec3(0.95, 0.97, 1.0) * t2.x * 0.95 * qFade;
            }
        }
    }

    // Filmic soft tone-mapping + subtle vignette
    col = col / (1.0 + col * 0.40);
    col *= 1.0 - 0.20 * smoothstep(0.85, 1.95, rLen);

    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
