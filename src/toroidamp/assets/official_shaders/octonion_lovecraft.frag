// ToroidAMP Official GPU Visualizer: Octonion Rebel (Lovecraft Tribute)
//
// Musical Thesis:
// An 8-vertex eldritch octonion lattice warps with bass curvature, spins through
// non-Euclidean mids, ignites 8 Lovecraftian arcane sigils from its tips via
// spectrum & treble energy, and summons H.P. Lovecraft in the core — alternating
// between his calm sinister stare and double-metal-horns grin to the compass of
// the beat — crowned by a glowing "REBEL WITH A CAUSE!!!" incantation.
//
// [texture0] assets/images/lovecraft_rebel_1.png
// [texture1] assets/images/lovecraft_rebel_2.png
// [param:float] u_speed: Arcane Rotation = 1.0 (0.1 .. 3.0)
// [param:float] u_glow: Eldritch Glow = 1.15 (0.3 .. 2.5)
// [param:float] u_runeScale: Sigil Size = 1.0 (0.4 .. 1.8)
// [param:float] u_portraitScale: Core Portrait = 1.0 (0.6 .. 1.45)
// [param:color] u_colorA: Primary Cyan = #00F0FF
// [param:color] u_colorB: Abyss Magenta = #D91BFF
// [param:color] u_colorC: Arcane Acid = #39FF88

const float PI  = 3.14159265359;
const float TAU = 6.28318530718;

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float sdSegment(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h);
}

float sdCircle(vec2 p, float r) {
    return abs(length(p) - r);
}

float sdArc(vec2 p, float r, float a0, float a1) {
    float a = atan(p.y, p.x);
    float mid = 0.5 * (a0 + a1);
    float halfSpan = 0.5 * (a1 - a0);
    float da = mod(a - mid + PI, TAU) - PI;
    if (abs(da) <= halfSpan) {
        return abs(length(p) - r);
    }
    vec2 e0 = r * vec2(cos(a0), sin(a0));
    vec2 e1 = r * vec2(cos(a1), sin(a1));
    return min(length(p - e0), length(p - e1));
}

// Vivid per-pixel eldritch palette blending user colors with iridescent phase
vec3 eldritchPalette(float t) {
    float w0 = 0.5 + 0.5 * cos(TAU * (t + 0.00));
    float w1 = 0.5 + 0.5 * cos(TAU * (t + 0.33));
    float w2 = 0.5 + 0.5 * cos(TAU * (t + 0.67));
    vec3 col = u_colorA * w0 + u_colorB * w1 + u_colorC * w2;
    return col / max(w0 + w1 + w2, 0.001);
}

// 8 distinct procedural Lovecraftian arcane sigil SDFs (id: 0..7)
float sdArcaneRune(vec2 p, int id, float s) {
    p /= max(s, 1e-4);
    float d = 1e5;

    if (id == 0) {
        // Elder Sign branch
        d = min(d, sdSegment(p, vec2(0.0, -0.85), vec2(0.0, 0.85)));
        d = min(d, sdSegment(p, vec2(0.0, 0.45), vec2(-0.55, 0.78)));
        d = min(d, sdSegment(p, vec2(0.0, 0.45), vec2(0.55, 0.78)));
        d = min(d, sdSegment(p, vec2(0.0, 0.05), vec2(-0.62, -0.25)));
        d = min(d, sdSegment(p, vec2(0.0, 0.05), vec2(0.62, -0.25)));
        d = min(d, sdSegment(p, vec2(-0.32, -0.58), vec2(0.32, -0.58)));
    } else if (id == 1) {
        // Eye of Azathoth
        d = min(d, sdArc(p - vec2(0.0, -0.55), 0.92, 0.95, 2.19));
        d = min(d, sdArc(p - vec2(0.0,  0.55), 0.92, -2.19, -0.95));
        d = min(d, sdCircle(p, 0.28));
        d = min(d, sdSegment(p, vec2(0.0, -0.24), vec2(0.0, 0.24)));
    } else if (id == 2) {
        // Yellow Sign fork
        d = min(d, sdArc(p, 0.58, -0.4, 3.55));
        d = min(d, sdSegment(p, vec2(0.0, 0.58), vec2(0.0, -0.85)));
        d = min(d, sdSegment(p, vec2(-0.55, -0.35), vec2(0.0, 0.05)));
        d = min(d, sdSegment(p, vec2(0.55, -0.35), vec2(0.0, 0.05)));
        d = min(d, sdCircle(p - vec2(0.0, 0.22), 0.14));
    } else if (id == 3) {
        // R'lyeh Trident
        d = min(d, sdSegment(p, vec2(0.0, -0.85), vec2(0.0, 0.85)));
        d = min(d, sdArc(p - vec2(0.0, 0.35), 0.52, PI, TAU));
        d = min(d, sdSegment(p, vec2(-0.52, 0.35), vec2(-0.52, 0.78)));
        d = min(d, sdSegment(p, vec2(0.52, 0.35), vec2(0.52, 0.78)));
        d = min(d, sdSegment(p, vec2(-0.38, -0.45), vec2(0.38, -0.45)));
    } else if (id == 4) {
        // Yog-Sothoth Twin-Orb Gate
        d = min(d, sdCircle(p - vec2(0.0, 0.38), 0.32));
        d = min(d, sdCircle(p - vec2(0.0, -0.38), 0.32));
        d = min(d, sdSegment(p, vec2(-0.70, 0.0), vec2(0.70, 0.0)));
        d = min(d, sdSegment(p, vec2(-0.48, 0.70), vec2(0.48, -0.70)));
    } else if (id == 5) {
        // Necronomicon Hooked Sigil
        d = min(d, sdSegment(p, vec2(-0.45, -0.75), vec2(0.45, 0.75)));
        d = min(d, sdSegment(p, vec2(-0.45, 0.75), vec2(0.45, -0.75)));
        d = min(d, sdArc(p - vec2(0.0, 0.55), 0.36, 0.0, PI));
        d = min(d, sdSegment(p, vec2(-0.62, 0.0), vec2(0.62, 0.0)));
    } else if (id == 6) {
        // Cthulhu Tentacle Cross
        d = min(d, sdSegment(p, vec2(0.0, -0.82), vec2(0.0, 0.82)));
        d = min(d, sdArc(p - vec2(-0.42, 0.25), 0.42, -0.4, 2.5));
        d = min(d, sdArc(p - vec2(0.42, -0.25), 0.42, 2.74, 5.65));
        d = min(d, sdCircle(p, 0.20));
    } else {
        // Nyarlathotep Horned Spire
        d = min(d, sdSegment(p, vec2(-0.55, -0.72), vec2(0.0, 0.82)));
        d = min(d, sdSegment(p, vec2(0.55, -0.72), vec2(0.0, 0.82)));
        d = min(d, sdSegment(p, vec2(-0.62, -0.15), vec2(0.62, -0.15)));
        d = min(d, sdArc(p - vec2(0.0, -0.42), 0.34, 0.0, PI));
    }

    // Subtle outer containment halo around each sigil
    float halo = sdCircle(p, 1.04);
    d = min(d, halo * 1.15);
    return d * s;
}

// Crisp 5x7 bitmap glyph rows for "REBEL WITH A CAUSE!!!"
int glyphRow(int ch, int r) {
    // ch codes: 0=' ', 1=R, 2=E, 3=B, 4=L, 5=W, 6=I, 7=T, 8=H, 9=A, 10=C, 11=U, 12=S, 13=!
    if (ch == 1) { // R
        if (r==0||r==3) return 30;
        if (r==1||r==2||r==6) return 17;
        if (r==4) return 20;
        return 18;
    } else if (ch == 2) { // E
        if (r==0||r==6) return 31;
        if (r==3) return 30;
        return 16;
    } else if (ch == 3) { // B
        if (r==0||r==3||r==6) return 30;
        return 17;
    } else if (ch == 4) { // L
        return (r==6) ? 31 : 16;
    } else if (ch == 5) { // W
        if (r==3||r==4) return 21;
        if (r==5) return 27;
        return 17;
    } else if (ch == 6) { // I
        return (r==0||r==6) ? 31 : 4;
    } else if (ch == 7) { // T
        return (r==0) ? 31 : 4;
    } else if (ch == 8) { // H
        return (r==3) ? 31 : 17;
    } else if (ch == 9) { // A
        if (r==0) return 14;
        if (r==3) return 31;
        return 17;
    } else if (ch == 10) { // C
        if (r==0||r==6) return 14;
        if (r==1||r==5) return 17;
        return 16;
    } else if (ch == 11) { // U
        return (r==6) ? 14 : 17;
    } else if (ch == 12) { // S
        if (r==0) return 15;
        if (r==1||r==2) return 16;
        if (r==3) return 14;
        if (r==4||r==5) return 1;
        return 30;
    } else if (ch == 13) { // !
        return (r==5) ? 0 : 4;
    }
    return 0;
}

int rebelTextChar(int idx) {
    // "REBEL WITH A CAUSE!!!" (21 chars: 0..20)
    if (idx == 0)  return 1;  // R
    if (idx == 1)  return 2;  // E
    if (idx == 2)  return 3;  // B
    if (idx == 3)  return 2;  // E
    if (idx == 4)  return 4;  // L
    if (idx == 5)  return 0;  // space
    if (idx == 6)  return 5;  // W
    if (idx == 7)  return 6;  // I
    if (idx == 8)  return 7;  // T
    if (idx == 9)  return 8;  // H
    if (idx == 10) return 0;  // space
    if (idx == 11) return 9;  // A
    if (idx == 12) return 0;  // space
    if (idx == 13) return 10; // C
    if (idx == 14) return 9;  // A
    if (idx == 15) return 11; // U
    if (idx == 16) return 12; // S
    if (idx == 17) return 2;  // E
    if (idx == 18) return 13; // !
    if (idx == 19) return 13; // !
    if (idx == 20) return 13; // !
    return 0;
}

// Samples "REBEL WITH A CAUSE!!!" centered at origin in local text space
// Returns vec2(crispCore, softGlow)
vec2 sampleRebelText(vec2 p, float charH) {
    float cellW = charH * 0.72;
    float totalW = 21.0 * cellW;
    vec2 lp = vec2(p.x + totalW * 0.5, charH * 0.5 - p.y);
    if (lp.x < -cellW || lp.x > totalW + cellW || lp.y < -charH * 0.5 || lp.y > charH * 1.5) {
        return vec2(0.0);
    }

    float cx = lp.x / cellW;
    int idx = int(floor(cx));
    float fx = fract(cx);
    float fy = lp.y / charH;

    float core = 0.0;
    if (idx >= 0 && idx < 21 && fy >= 0.0 && fy < 1.0 && fx < 0.80) {
        int colIdx = int(floor(fx / 0.80 * 5.0));
        int rowIdx = int(floor(fy * 7.0));
        int ch = rebelTextChar(idx);
        int mask = glyphRow(ch, rowIdx);
        int bit = (mask >> (4 - colIdx)) & 1;
        if (bit == 1) {
            // Slight rounded sub-pixel shaping so letters look sleek, not harsh blocks
            vec2 sub = fract(vec2(fx / 0.80 * 5.0, fy * 7.0)) - 0.5;
            core = smoothstep(0.62, 0.36, length(sub));
        }
    }

    // 5-tap cross glow for neon bloom around letters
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
        if (qidx >= 0 && qidx < 21 && qfy >= 0.0 && qfy < 1.0 && qfx < 0.80) {
            int qc = int(floor(qfx / 0.80 * 5.0));
            int qr = int(floor(qfy * 7.0));
            int qm = glyphRow(rebelTextChar(qidx), qr);
            glow += float((qm >> (4 - qc)) & 1) * 0.35;
        }
    }
    return vec2(core, clamp(glow, 0.0, 1.5));
}

void main() {
    vec2 res = max(u_resolution, vec2(1.0));
    vec2 uv = gl_FragCoord.xy / res;
    float aspect = res.x / res.y;
    vec2 p = (uv - 0.5) * vec2(aspect, 1.0) * 2.0;

    // Explicit silence / musical energy state
    float rms = clamp(taRms, 0.0, 1.0);
    float bass = clamp(taBass, 0.0, 1.0);
    float mids = clamp(taMids, 0.0, 1.0);
    float treble = clamp(taTreble, 0.0, 1.0);
    float pulse = clamp(taBeatPulse, 0.0, 1.5);
    float activeAudio = smoothstep(0.015, 0.08, rms);

    // Subtle lift so the bottom banner ("REBEL WITH A CAUSE!!!") always has breathing room
    vec2 center = vec2(0.0, 0.06);
    vec2 pc = p - center;
    float rLen = length(pc);
    float ang = atan(pc.y, pc.x);

    // ---------------------------------------------------------
    // 1. NON-EUCLIDEAN VOID BACKDROP
    // ---------------------------------------------------------
    float swirl = sin(ang * 8.0 + u_time * 0.45 * u_speed - rLen * 4.5) * 0.5 + 0.5;
    float rings = sin(rLen * 14.0 - u_time * (0.9 + mids * 1.4) * u_speed) * 0.5 + 0.5;
    vec3 bgCol = vec3(0.012, 0.010, 0.024);
    bgCol += eldritchPalette(ang / TAU + u_time * 0.04) * swirl * rings * (0.04 + 0.09 * rms) * exp(-rLen * 1.25);

    // Subtle radial spectrum aura behind the octonion
    float specNormAngle = abs(mod(ang / TAU + 0.5, 1.0) * 2.0 - 1.0);
    int specIdx = clamp(int(specNormAngle * 63.0), 0, 63);
    float specVal = taSpectrum[specIdx];
    float auraR = 0.58 + bass * 0.06 + specVal * 0.14;
    float auraDist = abs(rLen - auraR);
    bgCol += eldritchPalette(specNormAngle + u_time * 0.08) * exp(-auraDist * 26.0) * (0.12 + 0.45 * rms);

    vec3 col = bgCol;

    // ---------------------------------------------------------
    // 2. OCTONION 8-VERTEX SDF LATTICE (PER-PIXEL VIVID COLOR)
    // ---------------------------------------------------------
    float spinA = u_time * (0.22 + mids * 0.45) * u_speed;
    float spinB = -u_time * (0.14 + mids * 0.25) * u_speed + bass * 0.28;

    // Compute the 8 octonion vertices (two interlocked 4-cycles with per-vertex spectral breath)
    vec2 verts[8];
    float baseRadius = 0.62 + bass * 0.08 + pulse * 0.035;
    for (int i = 0; i < 8; i++) {
        float fi = float(i);
        float band = taSpectrum[clamp(i * 7 + 2, 0, 63)];
        float a = fi * (TAU / 8.0) + ((i % 2 == 0) ? spinA : spinB);
        // Non-Euclidean hyperbolic breathing per basis unit
        float vr = baseRadius * (1.0 + 0.14 * band + 0.05 * sin(u_time * 1.7 + fi * 1.3));
        verts[i] = vr * vec2(cos(a), sin(a));
    }

    // Distance fields for:
    //  - {8/3} star-octagram chords (connects i -> (i+3)%8)
    //  - {8/2} dual hyper-squares (connects i -> (i+2)%8)
    //  - outer octonion perimeter (connects i -> (i+1)%8)
    float dStar = 1e5;
    float dSq   = 1e5;
    float dRim  = 1e5;
    float edgeColorPhase = 0.0;

    for (int i = 0; i < 8; i++) {
        int i3 = (i + 3) % 8;
        int i2 = (i + 2) % 8;
        int i1 = (i + 1) % 8;

        float ds = sdSegment(pc, verts[i], verts[i3]);
        if (ds < dStar) {
            dStar = ds;
            edgeColorPhase = float(i) / 8.0;
        }
        dSq  = min(dSq,  sdSegment(pc, verts[i], verts[i2]));
        dRim = min(dRim, sdSegment(pc, verts[i], verts[i1]));
    }

    // Hyperbolic inner sanctum ring (frames Lovecraft cleanly)
    float sanctumR = (0.37 + bass * 0.025) * u_portraitScale;
    float dSanctum = sdCircle(pc, sanctumR);

    // Emissive per-pixel shading (halo + saturated neon + hot white core)
    float colorShift = edgeColorPhase + ang / TAU * 0.5 + u_time * 0.11 + mids * 0.35;
    vec3 starCol = eldritchPalette(colorShift);
    vec3 sqCol   = eldritchPalette(colorShift + 0.38);
    vec3 rimCol  = eldritchPalette(ang / TAU - u_time * 0.09 + 0.65);

    float energyBoost = 0.65 + 0.85 * rms + 0.45 * pulse;

    // Star-octagram {8/3} — brightest hero lines
    float starHalo = exp(-dStar * 22.0) * 0.55;
    float starTube = exp(-dStar * 95.0) * 1.15;
    float starCore = exp(-dStar * 280.0) * 0.95;
    col += (starCol * (starHalo + starTube) + vec3(1.0) * starCore) * u_glow * energyBoost;

    // Dual squares {8/2} — secondary harmonic structure
    float sqHalo = exp(-dSq * 26.0) * 0.32;
    float sqTube = exp(-dSq * 110.0) * 0.72;
    col += (sqCol * (sqHalo + sqTube) + vec3(0.95, 0.98, 1.0) * exp(-dSq * 300.0) * 0.45) * u_glow * (0.55 + 0.65 * rms);

    // Outer octonion rim — delicate containment web
    float rimGlow = exp(-dRim * 36.0) * 0.25 + exp(-dRim * 140.0) * 0.48;
    col += rimCol * rimGlow * u_glow * (0.45 + 0.7 * treble);

    // ---------------------------------------------------------
    // 3. 8 LOVECRAFTIAN ARCANE RUNES ERUPTING FROM EACH TIP
    // ---------------------------------------------------------
    for (int i = 0; i < 8; i++) {
        float band = taSpectrum[clamp(i * 7 + 4, 0, 63)];
        vec2 tip = verts[i];
        vec2 outDir = normalize(tip + vec2(1e-5));

        // Tip vertex spark
        float tipDist = length(pc - tip);
        vec3 tipCol = eldritchPalette(float(i) / 8.0 + u_time * 0.14);
        col += (tipCol * exp(-tipDist * 32.0) * 0.9 + vec3(1.0) * exp(-tipDist * 110.0)) * (0.5 + band * 1.1 + treble * 0.6) * u_glow;

        // Arcane sigil floating just outside each tip
        float runePush = 0.165 + 0.065 * band + 0.03 * pulse;
        vec2 runePos = tip + outDir * runePush;
        vec2 rp = pc - runePos;
        float rRot = u_time * ((i % 2 == 0) ? 0.55 : -0.55) * u_speed + float(i) * 0.8;
        rp = rot2(rRot) * rp;

        float runeS = (0.088 + 0.028 * band + 0.015 * treble) * u_runeScale;
        if (length(rp) < runeS * 1.75) {
            float dRune = sdArcaneRune(rp, i, runeS);
            float runeIntensity = (0.45 + 1.15 * band + 0.75 * treble + 0.45 * pulse) * u_glow;
            vec3 runeCol = mix(tipCol, u_colorC, 0.35 + 0.35 * treble);
            col += runeCol * exp(-dRune * 55.0) * 0.45 * runeIntensity;
            col += runeCol * exp(-dRune * 170.0) * 1.05 * runeIntensity;
            col += vec3(1.0) * exp(-dRune * 380.0) * 0.85 * runeIntensity;
        }
    }

    // ---------------------------------------------------------
    // 4. CENTER TRIBUTE: H.P. LOVECRAFT (ALTERNATING POSES)
    // ---------------------------------------------------------
    // Beat-driven pose toggle:
    // - Silence: calm stare (taTexture0)
    // - Music: alternates on taBeatCount % 2, with instant metal-horns snap on strong beats!
    float poseTarget = 0.0;
    if (activeAudio > 0.15) {
        bool hornsBeat = ((taBeatCount % 2) == 1) || (taStrongBeat > 0);
        poseTarget = hornsBeat ? 1.0 : 0.0;
    }

    // Subtle snappy scale kick + micro-tilt on horns pose
    float portScale = (0.72 * u_portraitScale) * (1.0 + pulse * 0.055);
    vec2 puv = pc / max(portScale, 0.05);
    puv = rot2((poseTarget * 2.0 - 1.0) * 0.035 * pulse) * puv;
    vec2 texUV = puv * 0.5 + 0.5;

    if (texUV.x >= 0.0 && texUV.x <= 1.0 && texUV.y >= 0.0 && texUV.y <= 1.0) {
        // Chromatic aberration micro-kick on beat pulse
        float ca = 0.0045 * pulse + 0.0015 * treble;
        vec2 caOff = vec2(ca, 0.0);

        vec3 t0 = vec3(
            texture(taTexture0, texUV + caOff).r,
            texture(taTexture0, texUV).g,
            texture(taTexture0, texUV - caOff).b
        );
        vec3 t1 = vec3(
            texture(taTexture1, texUV + caOff).r,
            texture(taTexture1, texUV).g,
            texture(taTexture1, texUV - caOff).b
        );
        vec3 portrait = mix(t0, t1, poseTarget);

        // Smooth radial medallion + luminance key so pitch-black PNG background melts cleanly into the void
        float radialMask = smoothstep(0.50, 0.39, length(texUV - 0.5));
        float luma = dot(portrait, vec3(0.299, 0.587, 0.114));
        float inkMask = smoothstep(0.015, 0.085, luma);
        float alpha = radialMask * inkMask;

        // Subtle dark backing inside sanctum so overlapping octonion chords don't clutter his face
        float sanctumDark = smoothstep(sanctumR + 0.04, sanctumR - 0.06, rLen);
        col *= mix(1.0, 0.24, sanctumDark * 0.85);

        // Composite portrait with slight eldritch rim boost on beat
        vec3 litPortrait = portrait * (1.05 + 0.28 * pulse + 0.15 * rms);
        col = mix(col, litPortrait, alpha);
    }

    // Glowing sanctum ring framing Lovecraft
    vec3 sanctumCol = mix(u_colorA, u_colorB, 0.5 + 0.5 * sin(ang * 2.0 + u_time * 0.8));
    col += (sanctumCol * (exp(-dSanctum * 35.0) * 0.45 + exp(-dSanctum * 150.0) * 1.1) + vec3(1.0) * exp(-dSanctum * 320.0) * 0.7) * u_glow * (0.65 + 0.55 * pulse);

    // ---------------------------------------------------------
    // 5. INCANTATION BANNER: "REBEL WITH A CAUSE!!!"
    // ---------------------------------------------------------
    vec2 textOrigin = vec2(0.0, -0.82);
    vec2 tp = p - textOrigin;
    // Gentle eldritch wave on strong beats
    tp.y += sin(tp.x * 10.0 - u_time * 4.0) * 0.008 * (0.2 + pulse);

    float charH = 0.095;
    vec2 txt = sampleRebelText(tp, charH);
    if (txt.y > 0.001) {
        // Subtle dark plate behind text for razor readability over busy octonion arcs
        col *= mix(1.0, 0.42, clamp(txt.y * 0.65, 0.0, 0.65));
        vec3 txtNeon = eldritchPalette(tp.x * 0.45 + u_time * 0.18 + 0.1);
        float txtBoost = (0.85 + 0.65 * pulse + 0.45 * rms) * u_glow;
        col += txtNeon * txt.y * 0.95 * txtBoost;
        col += vec3(1.0, 0.98, 1.0) * txt.x * (1.15 + 0.45 * pulse);
    }

    // Filmic soft tone-mapping + subtle vignette so highlights stay lush, never clipped muddy
    col = col / (1.0 + col * 0.35);
    col *= 1.0 - 0.18 * smoothstep(0.8, 1.9, length(p));

    fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
