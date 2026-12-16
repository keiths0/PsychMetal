// The checkerboard demo's checks (checkerboard_demo.py, PsychMetalCheckerboardDemo.m,
// the phone's Rotating checkerboard): black and white checks in wedges around the
// centre and rings out from it, the rings spaced linearly or logarithmically in
// eccentricity. Every edge is antialiased over one pixel.
// p[0]: inner radius and outer radius (pixels), wedges, rings (one check deep each).
// p[1]: polarity (+1, or -1 to swap black and white: the contrast reversal);
//       how far the rings have moved out, in rings, 0 to 2 (the expansion);
//       spacing (1 logarithmic, 0 linear).
// pixel is the offset from the patch centre; the demo turns the patch with
// DrawShader's angle.

// A square wave of x, +1 or -1, period 2, its steps antialiased over one pixel
// (dx is the change in x per pixel): sin(pi x) / (pi dx) is the signed distance
// to the nearest step, in pixels.
float checkerEdge(float x, float dx) {
    return clamp(sin(3.141592653589793 * x) / (3.141592653589793 * max(dx, 1e-6)), -1.0, 1.0);
}

float4 psychmetal_main(float2 pixel, float2 uv, constant float4 *p) {
    float r0 = p[0].x, R = p[0].y, wedges = p[0].z, rings = p[0].w;
    float r = max(length(pixel), 1e-3);
    float u = atan2(pixel.y, pixel.x) * wedges / 6.283185307179586;      // one per wedge
    // Changes per pixel are worked out, not taken from the GPU's derivatives:
    // atan2 jumps by a full turn on one line, and fwidth would blur it.
    float du = wedges / (6.283185307179586 * r);
    float v, dv;
    if (p[1].z > 0.5) {
        // Logarithmic: every ring the same factor wider than the one inside it, so a
        // shift outward moves each ring out and widens it.
        v = log(r / r0) * rings / log(R / r0);
        dv = rings / (r * log(R / r0));
    } else {
        v = (r - r0) * rings / (R - r0);
        dv = rings / (R - r0);
    }
    v -= p[1].y;
    float level = 0.5 + 0.5 * p[1].x * checkerEdge(u, du) * checkerEdge(v, dv);
    float inside = clamp(R - r + 0.5, 0.0, 1.0) * clamp(r - r0 + 0.5, 0.0, 1.0);   // antialiased rims
    return float4(level, level, level, inside);
}
