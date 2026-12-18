/* =========================================================================
 * TITANS OF WAR — over-the-shoulder arena renderer (MMC5 ExGrafix)
 *
 * Each arena is a lane of cover: 3 player cover rows x 3 columns, facing two
 * enemy cover rows at the far end. For every player cover spot the renderer
 * draws the arena from a camera behind the player's right shoulder and
 * encodes it as a full 32x30 ExGrafix screen: every tile picks its own 4 KB
 * CHR bank and its own palette, so a screen may use 960 unique tiles.
 *
 * The mesh, shading and tile encoder come from Colossus Zero 3D's overworld
 * renderer (tools/render_9rooms.c in that project), whose pre-rendered 3D
 * look was inspired by Benj Edwards' BX3D (https://www.bxfoundry.com/bx3d/).
 *
 * Outputs (all in gen/):
 *   arena{A}_tiles.bin   unique 16-byte CHR tiles, tile 0 = solid black
 *   arena{A}_views.bin   9 views x (960 x u16 tile index + 960 palette bytes)
 *   arena{A}_view{V}.ppm preview of what the NES will show
 *   arenas.json          palettes, enemy node projections, charge paths
 * ========================================================================= */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <limits.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

#define NUM_ARENAS  3
#define NUM_ROWS    3                   /* player cover rows (advance with UP) */
#define NUM_COLS    3                   /* player cover columns (dash with LEFT/RIGHT) */
#define NUM_VIEWS   (NUM_ROWS * NUM_COLS)
#define SCR_W       256
#define SCR_H       240
#define SS          2
#define SS_W        (SCR_W * SS)
#define SS_H        (SCR_H * SS)
#define TW          32
#define TH          30
#define NTILES      (TW * TH)
#define MAX_TILES   16000
#define FOCAL       400.0f              /* px at 1x */
#define NEAR_Z      0.15f
#define NUM_ENODES  6                   /* 2 rows x 3 columns of enemy cover */
#define CHARGE_STEPS 8

typedef struct { uint8_t r, g, b; } RGB;
typedef struct { float x, y, z; } Vec3;

static const RGB NES_PAL[64] = {
    { 84, 84, 84},{  0, 30,116},{  8, 16,144},{ 48,  0,136},{ 68,  0,100},{ 92,  0, 48},{ 84,  4,  0},{ 60, 24,  0},
    { 32, 42,  0},{  8, 58,  0},{  0, 64,  0},{  0, 60,  0},{  0, 50, 60},{  0,  0,  0},{  0,  0,  0},{  0,  0,  0},
    {152,150,152},{  8, 76,196},{ 48, 50,236},{ 92, 30,228},{136, 20,176},{160, 20,100},{152, 34, 32},{120, 60,  0},
    { 84, 90,  0},{ 40,114,  0},{  8,124,  0},{  0,118, 40},{  0,102,120},{  0,  0,  0},{  0,  0,  0},{  0,  0,  0},
    {236,238,236},{ 76,154,236},{120,124,236},{176, 98,236},{228, 84,236},{236, 88,180},{236,106,100},{212,136, 32},
    {160,170,  0},{116,196,  0},{ 76,208, 32},{ 56,204,108},{ 56,180,204},{ 60, 60, 60},{  0,  0,  0},{  0,  0,  0},
    {236,238,236},{168,204,236},{188,188,236},{212,178,236},{236,174,236},{236,174,212},{236,180,176},{228,196,144},
    {204,210,120},{180,222,120},{168,226,144},{152,226,180},{160,214,228},{160,162,160},{  0,  0,  0},{  0,  0,  0}
};

static const float BAYER4[4][4] = {
    { -0.46875f,  0.03125f, -0.34375f,  0.15625f },
    {  0.28125f, -0.21875f,  0.40625f, -0.09375f },
    { -0.28125f,  0.21875f, -0.40625f,  0.09375f },
    {  0.46875f, -0.03125f,  0.34375f, -0.15625f },
};

/* Lane layout, metres. +Y is toward the enemy, +Z is up. */
static const float COL_X[NUM_COLS]  = { -4.5f, 0.0f, 4.5f };
static const float ROW_Y[NUM_ROWS]  = {  0.0f, 3.0f, 6.0f };
static const float EROW_Y[2]        = { 14.0f, 11.0f };   /* enemy rows: back, front */
#define ENEMY_H      1.95f
#define EXPOSE_DX    1.45f

/* =========================================================================
 * ARENA DEFINITIONS
 * Palette 0 colour 3 must stay $30: the HUD font uses it on every screen.
 * ========================================================================= */
typedef struct {
    const char *name;
    uint8_t pal[16];
    Vec3 sun;
    float ambient, sun_k;
    RGB sky_top, sky_hor, fog;
    float fog_near, fog_far;
    float slope;            /* ground rises this much per metre of +Y */
    int indoor;             /* 1 = sky is the tomb's dark vault */
} ArenaDef;

static const ArenaDef ARENAS[NUM_ARENAS] = {
    { "TOMB OF KINGS",
      { 0x0F,0x00,0x10,0x30,  0x0F,0x07,0x17,0x27,  0x0F,0x17,0x27,0x37,  0x0F,0x07,0x27,0x38 },
      { 0.25f, -0.35f, 0.90f }, 0.42f, 0.70f,
      {  8,  6,  4 }, { 40, 26, 14 }, { 70, 44, 22 }, 14.0f, 60.0f, 0.0f, 1 },
    { "GLASS DESERT",
      { 0x0F,0x00,0x10,0x30,  0x0F,0x11,0x21,0x31,  0x0F,0x07,0x17,0x27,  0x0F,0x17,0x27,0x37 },
      { -0.50f, -0.45f, 0.70f }, 0.32f, 0.85f,
      { 30, 70, 200 }, { 120, 170, 230 }, { 214, 176, 130 }, 22.0f, 120.0f, 0.0f, 0 },
    { "SPINE OF THE WORLD",
      { 0x0F,0x00,0x10,0x30,  0x0F,0x01,0x21,0x31,  0x0F,0x07,0x17,0x27,  0x0F,0x09,0x19,0x29 },
      { 0.45f, -0.35f, 0.75f }, 0.34f, 0.80f,
      { 30, 60, 170 }, { 170, 190, 220 }, { 190, 200, 220 }, 18.0f, 80.0f, 0.22f, 0 },
};

/* =========================================================================
 * NOISE
 * ========================================================================= */
static inline float hash2f(int x, int y) {
    uint32_t h = (uint32_t)x * 374761393u + (uint32_t)y * 668265263u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return (float)((h ^ (h >> 16)) & 0xFFFF) / 65535.0f;
}
static inline float vnoise2(float x, float y) {
    int ix = (int)floorf(x), iy = (int)floorf(y);
    float fx = x - ix, fy = y - iy;
    float ux = fx * fx * (3.0f - 2.0f * fx), uy = fy * fy * (3.0f - 2.0f * fy);
    float a = hash2f(ix, iy), b = hash2f(ix + 1, iy);
    float c = hash2f(ix, iy + 1), d = hash2f(ix + 1, iy + 1);
    return (a + (b - a) * ux) + ((c + (d - c) * ux) - (a + (b - a) * ux)) * uy;
}
static inline float fbm2(float x, float y) {
    return 0.58f * vnoise2(x, y) + 0.28f * vnoise2(x * 2.03f + 7.1f, y * 2.01f - 3.4f)
         + 0.14f * vnoise2(x * 4.11f - 2.7f, y * 3.97f + 5.9f);
}

/* =========================================================================
 * MESH
 * ========================================================================= */
enum { MAT_FLOOR, MAT_SAND, MAT_ROCK, MAT_BLOCK, MAT_WOOD, MAT_METAL, MAT_GLOW, MAT_SNOW, MAT_PLAIN, MAT_FLAG };

/* Allowed palettes per material (bit mask; last entry: sky). Each tile takes
 * the mask of its most common material and pays a penalty for any palette
 * outside it, which keeps one surface in one family of colours instead of a
 * patchwork of near misses. */
#define MAT_SKY 10
static const uint8_t PAL_PREF[3][11] = {
    /* FLOOR SAND ROCK BLOCK WOOD METAL GLOW SNOW PLAIN FLAG SKY */
    {  0x6,  0x6, 0x6, 0x6,  0x2, 0x8,  0x8, 0x1, 0x2,  0x2, 0x2 },
    {  0xC,  0xC, 0xC, 0xC,  0xC, 0xC,  0xC, 0x1, 0xC,  0x4, 0x2 },
    {  0x1,  0x1, 0x1, 0x1,  0x4, 0x1,  0x4, 0x1, 0x8,  0x4, 0x2 },
};
#define PAL_PENALTY 5.0f

typedef struct {
    Vec3 v0, v1, v2, n0, n1, n2, fn;
    float r, g, b, em;
    uint8_t mat, oid;
} Tri;

static Tri *g_tris; static int g_ntris, g_cap;
static int g_oid = 1;
static int g_arena;

static inline Vec3 v3(float x, float y, float z) { return (Vec3){ x, y, z }; }
static inline Vec3 vsub(Vec3 a, Vec3 b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
static inline Vec3 vadd(Vec3 a, Vec3 b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
static inline Vec3 vmul(Vec3 a, float k) { return v3(a.x * k, a.y * k, a.z * k); }
static inline float vdot(Vec3 a, Vec3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline Vec3 vcross(Vec3 a, Vec3 b) { return v3(a.y*b.z - a.z*b.y, a.z*b.x - a.x*b.z, a.x*b.y - a.y*b.x); }
static inline Vec3 vnorm(Vec3 v) { float l = sqrtf(vdot(v, v)); return l < 1e-6f ? v3(0,0,1) : vmul(v, 1.0f / l); }

static void add_tri_n(Vec3 a, Vec3 b, Vec3 c, Vec3 na, Vec3 nb, Vec3 nc,
                      float r, float g, float bl, float em, uint8_t mat, uint8_t oid) {
    Vec3 fn = vcross(vsub(b, a), vsub(c, a));
    float l = sqrtf(vdot(fn, fn));
    if (l < 1e-7f) return;
    if (g_ntris >= g_cap) { g_cap = g_cap ? g_cap * 2 : 65536; g_tris = realloc(g_tris, (size_t)g_cap * sizeof(Tri)); }
    g_tris[g_ntris++] = (Tri){ a, b, c, vnorm(na), vnorm(nb), vnorm(nc), vmul(fn, 1.0f / l), r, g, bl, em, mat, oid };
}
static void add_tri(Vec3 a, Vec3 b, Vec3 c, float r, float g, float bl, float em, uint8_t mat, uint8_t oid) {
    Vec3 n = vnorm(vcross(vsub(b, a), vsub(c, a)));
    add_tri_n(a, b, c, n, n, n, r, g, bl, em, mat, oid);
}
static void add_quad(Vec3 a, Vec3 b, Vec3 c, Vec3 d, float r, float g, float bl, float em, uint8_t mat, uint8_t oid) {
    add_tri(a, b, c, r, g, bl, em, mat, oid);
    add_tri(a, c, d, r, g, bl, em, mat, oid);
}
/* Axis-aligned box, optionally rotated about Z by rot (radians) around its centre */
static void add_box_r(float cx, float cy, float z0, float sx, float sy, float h, float rot,
                      float r, float g, float bl, float em, uint8_t mat) {
    uint8_t oid = (uint8_t)g_oid++;
    float c = cosf(rot), s = sinf(rot);
    Vec3 p[8];
    for (int i = 0; i < 8; i++) {
        float lx = (i & 1) ? sx * 0.5f : -sx * 0.5f;
        float ly = (i & 2) ? sy * 0.5f : -sy * 0.5f;
        float lz = (i & 4) ? z0 + h : z0;
        p[i] = v3(cx + c * lx - s * ly, cy + s * lx + c * ly, lz);
    }
    add_quad(p[4], p[5], p[7], p[6], r, g, bl, em, mat, oid);  /* top */
    add_quad(p[0], p[2], p[3], p[1], r, g, bl, em, mat, oid);  /* bottom */
    add_quad(p[0], p[1], p[5], p[4], r, g, bl, em, mat, oid);  /* -y */
    add_quad(p[2], p[6], p[7], p[3], r, g, bl, em, mat, oid);  /* +y */
    add_quad(p[0], p[4], p[6], p[2], r, g, bl, em, mat, oid);  /* -x */
    add_quad(p[1], p[3], p[7], p[5], r, g, bl, em, mat, oid);  /* +x */
}
static void add_box(float cx, float cy, float z0, float sx, float sy, float h,
                    float r, float g, float bl, float em, uint8_t mat) {
    add_box_r(cx, cy, z0, sx, sy, h, 0.0f, r, g, bl, em, mat);
}
/* Upright prism / cylinder / cone */
static void add_prism(float cx, float cy, float z0, float z1, float r0, float r1, int sides, float rot,
                      float r, float g, float bl, float em, uint8_t mat, int smooth) {
    uint8_t oid = (uint8_t)g_oid++;
    float dz = z1 - z0, dr = r0 - r1, sl = sqrtf(dz*dz + dr*dr);
    float nz = sl > 1e-5f ? dr / sl : 0.0f, nr = sl > 1e-5f ? dz / sl : 1.0f;
    for (int i = 0; i < sides; i++) {
        float a0 = rot + i * 2.0f * (float)M_PI / sides, a1 = rot + (i + 1) * 2.0f * (float)M_PI / sides;
        Vec3 b0 = v3(cx + cosf(a0)*r0, cy + sinf(a0)*r0, z0), b1 = v3(cx + cosf(a1)*r0, cy + sinf(a1)*r0, z0);
        Vec3 t0 = v3(cx + cosf(a0)*r1, cy + sinf(a0)*r1, z1), t1 = v3(cx + cosf(a1)*r1, cy + sinf(a1)*r1, z1);
        if (smooth) {
            Vec3 n0 = v3(cosf(a0)*nr, sinf(a0)*nr, nz), n1 = v3(cosf(a1)*nr, sinf(a1)*nr, nz);
            add_tri_n(b0, b1, t1, n0, n1, n1, r, g, bl, em, mat, oid);
            add_tri_n(b0, t1, t0, n0, n1, n0, r, g, bl, em, mat, oid);
        } else add_quad(b0, b1, t1, t0, r, g, bl, em, mat, oid);
        if (r1 > 0.02f) add_tri(v3(cx, cy, z1), t0, t1, r, g, bl, em, mat, oid);
    }
}
/* Cylinder lying along the X axis (fallen pillar, log) */
static void add_log(float x0, float x1, float cy, float cz, float rad, int sides,
                    float r, float g, float bl, uint8_t mat) {
    uint8_t oid = (uint8_t)g_oid++;
    for (int i = 0; i < sides; i++) {
        float a0 = i * 2.0f * (float)M_PI / sides, a1 = (i + 1) * 2.0f * (float)M_PI / sides;
        Vec3 n0 = v3(0, cosf(a0), sinf(a0)), n1 = v3(0, cosf(a1), sinf(a1));
        Vec3 p00 = v3(x0, cy + n0.y*rad, cz + n0.z*rad), p01 = v3(x0, cy + n1.y*rad, cz + n1.z*rad);
        Vec3 p10 = v3(x1, cy + n0.y*rad, cz + n0.z*rad), p11 = v3(x1, cy + n1.y*rad, cz + n1.z*rad);
        add_tri_n(p00, p10, p11, n0, n0, n1, r, g, bl, 0, mat, oid);
        add_tri_n(p00, p11, p01, n0, n1, n1, r, g, bl, 0, mat, oid);
        add_tri(v3(x0, cy, cz), p01, p00, r, g, bl, 0, mat, oid);
        add_tri(v3(x1, cy, cz), p10, p11, r, g, bl, 0, mat, oid);
    }
}
/* Lumpy boulder */
static void add_boulder(float cx, float cy, float z0, float rad, float h, float seed,
                        float r, float g, float bl, uint8_t mat) {
    uint8_t oid = (uint8_t)g_oid++;
    enum { SEG = 12, RING = 5 };
    Vec3 p[RING + 1][SEG + 1];
    for (int j = 0; j <= RING; j++) {
        float phi = j * (float)M_PI * 0.5f / RING;
        for (int i = 0; i <= SEG; i++) {
            float a = (i % SEG) * 2.0f * (float)M_PI / SEG;
            float n = 0.78f + 0.36f * fbm2(cosf(a) * 1.7f + seed, sinf(a) * 1.7f + phi * 2.3f);
            p[j][i] = v3(cx + cosf(a) * cosf(phi) * rad * n, cy + sinf(a) * cosf(phi) * rad * n,
                         z0 - 0.2f + sinf(phi) * h * (0.85f + 0.25f * n));
        }
    }
    for (int j = 0; j < RING; j++)
        for (int i = 0; i < SEG; i++) {
            Vec3 a = p[j][i], b = p[j][i+1], c = p[j+1][i+1], d = p[j+1][i];
            Vec3 na = vnorm(v3(a.x - cx, a.y - cy, (a.z - z0) * 1.3f + 0.4f));
            Vec3 nb = vnorm(v3(b.x - cx, b.y - cy, (b.z - z0) * 1.3f + 0.4f));
            Vec3 nc = vnorm(v3(c.x - cx, c.y - cy, (c.z - z0) * 1.3f + 0.4f));
            Vec3 nd = vnorm(v3(d.x - cx, d.y - cy, (d.z - z0) * 1.3f + 0.4f));
            add_tri_n(a, b, c, na, nb, nc, r, g, bl, 0, mat, oid);
            if (j < RING - 1) add_tri_n(a, c, d, na, nc, nd, r, g, bl, 0, mat, oid);
        }
}

/* Ground height: a lane that is flat at every cover spot, optionally rising (mountain) */
static float ground_z(float x, float y) {
    const ArenaDef *ar = &ARENAS[g_arena];
    float z = ar->slope * y;
    if (g_arena == 1) {
        /* Dunes swell away from the lane */
        float side = fmaxf(0.0f, fabsf(x) - 7.5f);
        z += 0.35f * sinf(x * 0.35f + y * 0.21f) * fminf(1.0f, side * 0.3f) + side * side * 0.05f;
        z += 0.25f * (fbm2(x * 0.15f, y * 0.15f) - 0.5f);
    } else if (g_arena == 2) {
        float side = fmaxf(0.0f, fabsf(x) - 8.0f);
        z += side * side * 0.12f + 0.4f * (fbm2(x * 0.2f, y * 0.2f) - 0.5f);
    }
    return z;
}

static void add_ground(float x0, float x1, float y0, float y1, float step, float r, float g, float bl, uint8_t mat) {
    int nx = (int)ceilf((x1 - x0) / step), ny = (int)ceilf((y1 - y0) / step);
    for (int j = 0; j < ny; j++)
        for (int i = 0; i < nx; i++) {
            float ax = x0 + i * step, ay = y0 + j * step, bx = ax + step, by = ay + step;
            Vec3 a = v3(ax, ay, ground_z(ax, ay)), b = v3(bx, ay, ground_z(bx, ay));
            Vec3 c = v3(bx, by, ground_z(bx, by)), d = v3(ax, by, ground_z(ax, by));
            add_quad(a, b, c, d, r, g, bl, 0, mat, 0);
        }
}

/* ---- Cover pieces, themed per arena ---- */
static void cover_piece(float x, float y, float w, int kind) {
    float z = ground_z(x, y);
    switch (g_arena) {
    case 0: /* tomb: sarcophagi, fallen pillar drums, rubble */
        if (kind == 0) {
            add_box(x, y, z, w, 0.9f, 0.85f, 150, 112, 70, 0, MAT_BLOCK);
            add_box(x, y, z + 0.85f, w + 0.15f, 1.05f, 0.18f, 170, 130, 84, 0, MAT_BLOCK);
            add_box(x - w * 0.25f, y - 0.53f, z + 0.25f, w * 0.3f, 0.06f, 0.4f, 196, 150, 60, 0.15f, MAT_METAL);
        } else if (kind == 1) {
            add_log(x - w * 0.5f, x + w * 0.5f, y, z + 0.5f, 0.5f, 12, 160, 130, 96, MAT_BLOCK);
        } else {
            add_boulder(x - 0.5f, y, z, 0.75f, 1.0f, x * 1.3f + y, 120, 96, 70, MAT_ROCK);
            add_boulder(x + 0.55f, y + 0.1f, z, 0.6f, 0.8f, x + y * 2.1f, 112, 90, 66, MAT_ROCK);
        }
        break;
    case 1: /* desert: sandstone blocks, rocks, hull plates */
        if (kind == 0) {
            add_box_r(x, y, z - 0.1f, w, 0.9f, 1.05f, 0.0f, 214, 150, 80, 0, MAT_BLOCK);
        } else if (kind == 1) {
            add_box_r(x, y, z - 0.2f, w, 0.35f, 1.3f, 0.12f, 150, 92, 60, 0, MAT_METAL);
            add_box_r(x + 0.3f, y + 0.25f, z - 0.2f, w * 0.5f, 0.3f, 0.8f, -0.3f, 140, 84, 56, 0, MAT_METAL);
        } else {
            add_boulder(x, y, z, 0.95f, 1.1f, x * 0.7f + y, 170, 110, 70, MAT_ROCK);
        }
        break;
    default: /* mountain: boulders, timber barricades, cairns */
        if (kind == 0) {
            add_boulder(x, y, z, 1.0f, 1.15f, x * 1.9f + y * 0.3f, 120, 120, 128, MAT_ROCK);
        } else if (kind == 1) {
            for (int k = 0; k < 5; k++) {
                float px = x - w * 0.5f + (k + 0.5f) * w / 5.0f;
                add_prism(px, y, z - 0.1f, z + 1.15f + 0.12f * (k & 1), 0.17f, 0.12f, 6, 0.0f, 130, 86, 50, 0, MAT_WOOD, 1);
            }
            add_log(x - w * 0.55f, x + w * 0.55f, y - 0.2f, z + 0.75f, 0.1f, 6, 110, 72, 40, MAT_WOOD);
        } else {
            for (int k = 0; k < 3; k++)
                add_boulder(x + (k - 1) * 0.6f, y, z + 0.0f, 0.55f, 0.75f + 0.2f * (k == 1), x + k * 3.1f + y, 128, 128, 136, MAT_ROCK);
        }
        break;
    }
}

/* ---- Scenery ---- */
static void build_tomb(void) {
    add_ground(-11, 11, -8, 40, 1.0f, 150, 118, 80, MAT_FLOOR);
    /* Side walls with pillars and torches */
    for (int s = -1; s <= 1; s += 2) {
        add_box(s * 11.6f, 16, -0.2f, 1.2f, 50, 9.5f, 120, 92, 62, 0, MAT_BLOCK);
        for (int k = 0; k < 7; k++) {
            float py = -4 + k * 6.0f;
            add_prism(s * 10.2f, py, 0, 8.5f, 0.85f, 0.75f, 10, 0.0f, 168, 132, 90, 0, MAT_BLOCK, 1);
            add_box(s * 10.2f, py, 8.2f, 2.2f, 2.2f, 0.6f, 150, 116, 80, 0, MAT_BLOCK);
            if (k & 1) {
                add_box(s * 9.25f, py, 3.0f, 0.25f, 0.25f, 0.5f, 90, 60, 30, 0, MAT_WOOD);
                add_prism(s * 9.25f, py, 3.5f, 4.2f, 0.28f, 0.05f, 6, 0.0f, 255, 170, 60, 1.0f, MAT_GLOW, 1);
            }
        }
    }
    /* Ceiling beams over a broken roof */
    for (int k = 0; k < 9; k++) {
        float y = -6 + k * 5.0f;
        add_box(0, y, 8.6f, 24, 1.0f, 0.9f, 110, 84, 58, 0, MAT_BLOCK);
    }
    for (int k = 0; k < 9; k++)
        if (k != 3 && k != 6) add_box(0, -3.5f + k * 5.0f, 9.5f, 24, 4.0f, 0.5f, 70, 54, 40, 0, MAT_BLOCK);
    /* Back wall: a sealed tomb gate flanked by two seated kings */
    add_box(0, 33, 0, 24, 2, 11, 130, 100, 68, 0, MAT_BLOCK);
    add_box(0, 31.8f, 0, 5.0f, 0.6f, 6.5f, 70, 54, 40, 0, MAT_BLOCK);
    add_box(0, 31.5f, 6.2f, 6.0f, 0.8f, 0.8f, 200, 160, 70, 0.2f, MAT_METAL);
    for (int s = -1; s <= 1; s += 2) {
        float kx = s * 6.0f;
        add_box(kx, 30.5f, 0, 3.0f, 2.6f, 2.6f, 150, 118, 80, 0, MAT_BLOCK);          /* throne block */
        add_box(kx, 30.9f, 2.6f, 2.0f, 1.4f, 3.0f, 160, 126, 86, 0, MAT_BLOCK);       /* torso */
        add_prism(kx, 30.9f, 5.6f, 6.9f, 0.7f, 0.6f, 10, 0, 170, 134, 92, 0, MAT_BLOCK, 1); /* head */
        add_prism(kx, 30.9f, 6.9f, 7.8f, 0.75f, 0.2f, 8, 0, 200, 160, 70, 0.1f, MAT_METAL, 0); /* crown */
        add_box(kx, 29.5f, 2.6f, 2.2f, 1.2f, 0.6f, 160, 126, 86, 0, MAT_BLOCK);       /* knees */
    }
    /* Light shafts through the broken roof land as bright floor patches */
    add_box(-1.5f, 12.0f, 0.005f, 3.0f, 3.0f, 0.01f, 220, 170, 110, 0.35f, MAT_FLOOR);
    add_box(2.5f, 27.0f, 0.005f, 3.0f, 2.5f, 0.01f, 220, 170, 110, 0.35f, MAT_FLOOR);
    /* Extra rubble */
    add_boulder(-7.8f, 6.5f, 0, 0.9f, 0.7f, 3.3f, 120, 96, 70, MAT_ROCK);
    add_boulder(7.6f, 13.0f, 0, 1.1f, 0.8f, 5.1f, 120, 96, 70, MAT_ROCK);
    add_log(-9.0f, -5.5f, 25.0f, 0.5f, 0.5f, 12, 160, 130, 96, MAT_BLOCK);
}

static void build_desert(void) {
    add_ground(-30, 30, -8, 70, 1.25f, 214, 170, 104, MAT_SAND);
    /* Distant mesas */
    for (int k = 0; k < 6; k++) {
        float x = -60 + k * 24 + 6 * sinf(k * 2.1f);
        add_prism(x, 110 + 10 * (k & 1), -2, 14 + 6 * (k % 3), 11, 8, 7, k * 0.4f, 190, 110, 70, 0, MAT_ROCK, 0);
    }
    /* A half-buried colossus head: the crushed civilisation */
    add_prism(-11, 30, -2.0f, 4.5f, 3.6f, 3.0f, 14, 0.3f, 206, 170, 120, 0, MAT_BLOCK, 1);
    add_box(-11, 27.2f, 1.2f, 3.2f, 0.8f, 0.9f, 190, 140, 96, 0, MAT_BLOCK);     /* brow */
    add_box(-11, 27.0f, -0.4f, 1.2f, 1.0f, 1.6f, 196, 146, 100, 0, MAT_BLOCK);    /* nose */
    add_box(-11, 30, 4.5f, 6.0f, 6.0f, 0.6f, 200, 170, 80, 0.1f, MAT_METAL);       /* crown band */
    /* Broken colonnade */
    for (int k = 0; k < 5; k++) {
        float y = 2 + k * 7.0f, h = 2.0f + 3.5f * hash2f(k, 7);
        add_prism(12.5f, y, ground_z(12.5f, y) - 0.3f, h, 0.7f, 0.65f, 10, 0, 206, 182, 140, 0, MAT_BLOCK, 1);
    }
    add_log(5.5f, 10.5f, 26.0f, 0.55f, 0.55f, 12, 206, 182, 140, MAT_BLOCK);
    /* Crashed Unbar ship hull on the right horizon */
    add_box_r(20, 48, -1, 16, 5, 4, 0.5f, 150, 96, 64, 0, MAT_METAL);
    add_prism(26, 52, 2.5f, 9, 1.2f, 0.2f, 6, 0, 140, 88, 60, 0, MAT_METAL, 0);
    add_box(14, 44, 2.5f, 1.2f, 1.2f, 0.4f, 255, 90, 40, 0.9f, MAT_GLOW);
    add_boulder(-6.5f, 9.0f, ground_z(-6.5f, 9), 1.2f, 1.0f, 2.2f, 170, 110, 70, MAT_ROCK);
    add_boulder(7.2f, 19.5f, ground_z(7.2f, 19.5f), 1.0f, 0.8f, 4.2f, 170, 110, 70, MAT_ROCK);
}

static void build_mountain(void) {
    add_ground(-24, 24, -8, 60, 1.0f, 124, 122, 120, MAT_ROCK);
    /* Cliff walls rising on both sides */
    for (int s = -1; s <= 1; s += 2)
        for (int k = 0; k < 10; k++) {
            float y = -6 + k * 5.2f, x = s * (12.5f + 1.5f * hash2f(k, s + 3));
            add_boulder(x, y, ground_z(x, y) - 1.0f, 3.2f, 6.5f + 3 * hash2f(k, 9), k * 1.7f + s, 110, 108, 112, MAT_ROCK);
        }
    /* Pines on the ledges */
    for (int k = 0; k < 8; k++) {
        float s = (k & 1) ? 1.0f : -1.0f, y = 2 + k * 5.5f, x = s * (9.6f + hash2f(k, 4));
        float z = ground_z(x, y);
        add_prism(x, y, z, z + 1.0f, 0.18f, 0.15f, 6, 0, 90, 60, 36, 0, MAT_WOOD, 1);
        add_prism(x, y, z + 0.8f, z + 3.4f, 1.1f, 0.0f, 8, k * 0.3f, 40, 110, 60, 0, MAT_PLAIN, 0);
        add_prism(x, y, z + 2.2f, z + 4.4f, 0.8f, 0.0f, 8, k * 0.3f + 0.2f, 50, 120, 66, 0, MAT_PLAIN, 0);
    }
    /* Distant snowy peaks */
    for (int k = 0; k < 7; k++) {
        float x = -70 + k * 23, y = 120 + 15 * (k & 1), h = 40 + 18 * hash2f(k, 1);
        add_prism(x, y, -5, h, 22, 0.5f, 7, k * 0.7f, 150, 150, 165, 0, MAT_SNOW, 0);
    }
    /* Fortress gate at the summit */
    float gy = 44.0f, gz = ground_z(0, gy);
    add_box(-5, gy, gz - 0.5f, 4, 2, 6, 110, 108, 114, 0, MAT_BLOCK);
    add_box(5, gy, gz - 0.5f, 4, 2, 6, 110, 108, 114, 0, MAT_BLOCK);
    add_box(0, gy, gz + 4.0f, 6, 2, 2, 100, 98, 104, 0, MAT_BLOCK);
    add_box(0, gy + 0.6f, gz - 0.5f, 6, 0.4f, 4.5f, 120, 76, 44, 0, MAT_WOOD);
    for (int s = -1; s <= 1; s += 2) {
        add_box(s * 5.0f, gy - 1.3f, gz + 5.5f, 0.12f, 0.12f, 2.6f, 90, 60, 36, 0, MAT_WOOD);
        add_box(s * 5.0f + 0.55f, gy - 1.3f, gz + 6.9f, 1.0f, 0.05f, 1.2f, 190, 40, 40, 0, MAT_FLAG);
    }
}

/* Every arena shares the lane's cover layout */
static void build_cover(void) {
    for (int r = 0; r < NUM_ROWS; r++)
        for (int c = 0; c < NUM_COLS; c++)
            cover_piece(COL_X[c], ROW_Y[r] + 1.5f, 2.3f, (r + c) % 3);
    for (int er = 0; er < 2; er++)
        for (int c = 0; c < NUM_COLS; c++)
            cover_piece(COL_X[c], EROW_Y[er] - 1.0f, 2.1f, (er * 2 + c + 1) % 3);
}

/* =========================================================================
 * SHADOW MAP (orthographic from the sun over the lane)
 * ========================================================================= */
#define SMAP 512
static float g_smap[SMAP * SMAP];
static Vec3 g_sun, g_su, g_sv;
#define SM_SCALE 7.0f
#define SM_CX 0.0f
#define SM_CY 16.0f

static void build_shadow_map(void) {
    g_sun = vnorm(ARENAS[g_arena].sun);
    g_su = vnorm(vcross(v3(0, 0, 1), g_sun));
    g_sv = vcross(g_sun, g_su);
    for (int i = 0; i < SMAP * SMAP; i++) g_smap[i] = -1e9f;
    for (int t = 0; t < g_ntris; t++) {
        const Tri *tr = &g_tris[t];
        if (tr->mat == MAT_GLOW) continue;
        /* The tomb's roof is open to the light: beams don't shadow the hall */
        if (g_arena == 0 && fminf(tr->v0.z, fminf(tr->v1.z, tr->v2.z)) > 8.0f) continue;
        Vec3 vs[3] = { tr->v0, tr->v1, tr->v2 };
        float sx[3], sy[3], sz[3];
        for (int k = 0; k < 3; k++) {
            Vec3 d = v3(vs[k].x - SM_CX, vs[k].y - SM_CY, vs[k].z);
            sx[k] = vdot(d, g_su) * SM_SCALE + SMAP * 0.5f;
            sy[k] = vdot(d, g_sv) * SM_SCALE + SMAP * 0.5f;
            sz[k] = vdot(d, g_sun);
        }
        float den = (sy[1]-sy[2])*(sx[0]-sx[2]) + (sx[2]-sx[1])*(sy[0]-sy[2]);
        if (fabsf(den) < 1e-5f) continue;
        int x0 = (int)fmaxf(0, floorf(fminf(sx[0], fminf(sx[1], sx[2]))));
        int x1 = (int)fminf(SMAP - 1, ceilf(fmaxf(sx[0], fmaxf(sx[1], sx[2]))));
        int y0 = (int)fmaxf(0, floorf(fminf(sy[0], fminf(sy[1], sy[2]))));
        int y1 = (int)fminf(SMAP - 1, ceilf(fmaxf(sy[0], fmaxf(sy[1], sy[2]))));
        for (int py = y0; py <= y1; py++)
            for (int px = x0; px <= x1; px++) {
                float fx = px + 0.5f, fy = py + 0.5f;
                float w0 = ((sy[1]-sy[2])*(fx-sx[2]) + (sx[2]-sx[1])*(fy-sy[2])) / den;
                float w1 = ((sy[2]-sy[0])*(fx-sx[2]) + (sx[0]-sx[2])*(fy-sy[2])) / den;
                float w2 = 1 - w0 - w1;
                if (w0 < -1e-4f || w1 < -1e-4f || w2 < -1e-4f) continue;
                float z = w0*sz[0] + w1*sz[1] + w2*sz[2];
                if (z > g_smap[py * SMAP + px]) g_smap[py * SMAP + px] = z;
            }
    }
}
static float sample_shadow(Vec3 p) {
    Vec3 d = v3(p.x - SM_CX, p.y - SM_CY, p.z);
    float u = vdot(d, g_su) * SM_SCALE + SMAP * 0.5f, v = vdot(d, g_sv) * SM_SCALE + SMAP * 0.5f;
    float z = vdot(d, g_sun);
    int iu = (int)u, iv = (int)v;
    if (iu < 1 || iv < 1 || iu >= SMAP - 2 || iv >= SMAP - 2) return 1.0f;
    float lit = 0;
    for (int oy = -1; oy <= 1; oy++)
        for (int ox = -1; ox <= 1; ox++)
            if (z + 0.12f >= g_smap[(iv + oy) * SMAP + iu + ox]) lit += 1.0f / 9.0f;
    return lit;
}

/* =========================================================================
 * CAMERA
 * ========================================================================= */
typedef struct { Vec3 pos, fwd, right, up; } Camera;

static Camera camera_for(int row, int col) {
    Camera c;
    float px = COL_X[col], py = ROW_Y[row];
    c.pos = v3(px + 0.62f, py - 3.0f, ground_z(px, py) + 2.05f);
    Vec3 tgt = v3(px + 0.35f, py + 14.0f, ground_z(px, py + 14.0f) + 0.55f);
    c.fwd = vnorm(vsub(tgt, c.pos));
    c.right = vnorm(vcross(c.fwd, v3(0, 0, 1)));
    c.up = vcross(c.right, c.fwd);
    return c;
}
/* World -> 1x screen; returns depth (<= 0 if behind the camera) */
static float project(const Camera *c, Vec3 p, float *sx, float *sy) {
    Vec3 d = vsub(p, c->pos);
    float z = vdot(d, c->fwd);
    if (z < 1e-3f) return z;
    *sx = SCR_W * 0.5f + FOCAL * vdot(d, c->right) / z;
    *sy = SCR_H * 0.5f - FOCAL * vdot(d, c->up) / z;
    return z;
}

/* =========================================================================
 * RASTERIZER (2x2 supersampled, perspective-correct, near-plane clipped)
 * ========================================================================= */
typedef struct {
    float rgb[SS_W * SS_H * 3];
    float z[SS_W * SS_H];        /* camera depth, 1e9 = sky */
    uint8_t oid[SS_W * SS_H];
    uint8_t mat[SS_W * SS_H];
    uint8_t pref[SCR_W * SCR_H];
    uint8_t fb[SCR_W * SCR_H * 3];
    float grad[SCR_W * SCR_H];
} Render;

static Render g_r;

/* Occlusion line for a champion standing with his feet at world point `feet`:
 * scan the rendered depth buffer up from his feet, over the middle of his
 * width, while most of it is scenery clearly nearer than he is. Returns the
 * topmost such screen row (the NES hides sprite rows below it), or 255 if
 * nothing nearer covers his feet. */
static int occlusion_line(const Camera *c, Vec3 feet) {
    float fx, fy, hx, hy;
    float ze = project(c, feet, &fx, &fy);
    if (ze <= 0.5f) return 255;
    project(c, vadd(feet, v3(0, 0, ENEMY_H)), &hx, &hy);
    float hw = FOCAL * 0.28f / ze;                  /* middle of the body */
    int x0 = (int)((fx - hw) * SS), x1 = (int)((fx + hw) * SS);
    if (x0 < 0) x0 = 0;
    if (x1 > SS_W - 1) x1 = SS_W - 1;
    if (x1 <= x0) return 255;
    int line = 255;
    for (int y = (int)(fy * SS) - SS; y >= (int)(hy * SS) && y >= 0; y--) {
        if (y >= SS_H) continue;
        int occ = 0;
        for (int x = x0; x <= x1; x++)
            if (g_r.z[y * SS_W + x] < ze - 0.6f) occ++;
        if (occ * 2 <= (x1 - x0 + 1)) break;
        line = y / SS;
    }
    return line;
}

typedef struct { Vec3 c; Vec3 w; Vec3 n; } CVert;   /* camera space, world pos, normal */

static void shade_px(int idx, const Tri *tr, Vec3 wp, Vec3 n, float depth, const Camera *cam) {
    const ArenaDef *ar = &ARENAS[g_arena];
    float br = tr->r, bg = tr->g, bb = tr->b, em = tr->em, tex = 1.0f, spec = 0.0f;
    float wx = wp.x, wy = wp.y, wz = wp.z;
    switch (tr->mat) {
    case MAT_FLOOR: {
        int row = (int)floorf(wy / 1.2f);
        float fx = fmodf(wx + (row & 1) * 0.8f + 64.0f, 1.6f), fy = fmodf(wy + 64.0f, 1.2f);
        float var = 0.88f + 0.2f * hash2f((int)floorf((wx + (row & 1) * 0.8f) / 1.6f), row);
        tex = (fx < 0.08f || fy < 0.08f) ? 0.6f : var * (0.92f + 0.14f * fbm2(wx * 1.3f, wy * 1.3f));
        break; }
    case MAT_SAND: {
        float rip = sinf(wx * 2.2f + wy * 0.9f + 3.0f * vnoise2(wx * 0.3f, wy * 0.3f));
        tex = 0.9f + 0.08f * rip + 0.1f * (fbm2(wx * 0.2f, wy * 0.2f) - 0.5f);
        break; }
    case MAT_ROCK: case MAT_SNOW: {
        float warp = 1.5f * fbm2(wx * 0.4f, wy * 0.4f);
        float strata = 0.5f + 0.5f * sinf((wz + warp) * 3.2f);
        tex = 0.78f + 0.24f * strata + 0.1f * (vnoise2(wx * 2.1f + wz, wy * 2.1f) - 0.5f);
        if (tr->mat == MAT_SNOW || (g_arena == 2 && n.z > 0.75f && wz > 3.0f + 2.0f * vnoise2(wx * 0.5f, wy * 0.5f))) {
            br = 232; bg = 236; bb = 244; tex = 0.95f + 0.05f * strata;
        }
        break; }
    case MAT_BLOCK: {
        float course = fmodf(wz + 64.0f, 0.55f);
        float jt = fmodf(wx + wy + (((int)floorf(wz / 0.55f)) & 1) * 0.6f + 64.0f, 1.2f);
        tex = (course < 0.05f || (fabsf(n.z) < 0.5f && jt < 0.05f)) ? 0.66f
              : 0.9f + 0.16f * (fbm2(wx * 2.0f + wz, wy * 2.0f - wz) - 0.5f);
        break; }
    case MAT_WOOD:
        tex = 0.85f + 0.2f * sinf((wx + wy) * 9.0f + 4.0f * vnoise2(wz * 3.0f, wx));
        break;
    case MAT_METAL: {
        spec = 0.6f;
        float seam = fmodf(wz + wx * 0.3f + 64.0f, 0.9f);
        tex = seam < 0.05f ? 0.7f : 1.0f;
        break; }
    default: break;
    }
    float ndl = fmaxf(0.0f, vdot(n, g_sun));
    float sh = em > 0.5f ? 1.0f : sample_shadow(v3(wx + n.x * 0.05f, wy + n.y * 0.05f, wz + n.z * 0.05f));
    float hemi = ar->ambient * (0.75f + 0.25f * n.z);
    Vec3 vdir = vnorm(vsub(cam->pos, wp));
    Vec3 hv = vnorm(vadd(g_sun, vdir));
    float sp = spec > 0 ? spec * powf(fmaxf(0.0f, vdot(n, hv)), 12.0f) * sh : 0.0f;
    float shade = hemi + ndl * ar->sun_k * (0.15f + 0.85f * sh) + sp;
    if (g_arena == 0) {
        /* Torchlight: warm falloff from the nearest torch column */
        float best = 1e9f;
        for (int s = -1; s <= 1; s += 2)
            for (int k = 1; k < 7; k += 2) {
                float dx = wx - s * 9.25f, dy = wy - (-4 + k * 6.0f), dz = wz - 3.8f;
                float d2 = dx*dx + dy*dy + dz*dz;
                if (d2 < best) best = d2;
            }
        float torch = 2.2f / (1.0f + best * 0.18f);
        shade += torch * 0.55f;
        br *= 1.0f + torch * 0.25f; bb *= 1.0f - fminf(0.3f, torch * 0.2f);
    }
    if (em > 0) shade = shade * (1 - em) + 1.1f * em;
    shade *= tex;
    if (shade > 1.25f) shade = 1.25f;
    float cr = br * shade, cg = bg * shade, cb = bb * shade;
    /* Distance haze */
    float f = (depth - ar->fog_near) / (ar->fog_far - ar->fog_near);
    f = f < 0 ? 0 : f > 0.85f ? 0.85f : f;
    cr = cr * (1 - f) + ar->fog.r * f;
    cg = cg * (1 - f) + ar->fog.g * f;
    cb = cb * (1 - f) + ar->fog.b * f;
    g_r.rgb[idx*3+0] = fminf(255, cr);
    g_r.rgb[idx*3+1] = fminf(255, cg);
    g_r.rgb[idx*3+2] = fminf(255, cb);
}

static void raster_tri(const Camera *cam, const Tri *tr, CVert v[3]) {
    float sx[3], sy[3], iz[3];
    for (int k = 0; k < 3; k++) {
        iz[k] = 1.0f / v[k].c.z;
        sx[k] = (SCR_W * 0.5f + FOCAL * v[k].c.x * iz[k]) * SS;
        sy[k] = (SCR_H * 0.5f - FOCAL * v[k].c.y * iz[k]) * SS;
    }
    float area = (sx[1]-sx[0])*(sy[2]-sy[0]) - (sy[1]-sy[0])*(sx[2]-sx[0]);
    if (fabsf(area) < 1e-6f) return;
    int x0 = (int)floorf(fminf(sx[0], fminf(sx[1], sx[2]))), x1 = (int)ceilf(fmaxf(sx[0], fmaxf(sx[1], sx[2])));
    int y0 = (int)floorf(fminf(sy[0], fminf(sy[1], sy[2]))), y1 = (int)ceilf(fmaxf(sy[0], fmaxf(sy[1], sy[2])));
    if (x1 < 0 || y1 < 0 || x0 >= SS_W || y0 >= SS_H) return;
    if (x0 < 0) x0 = 0; if (y0 < 0) y0 = 0; if (x1 >= SS_W) x1 = SS_W - 1; if (y1 >= SS_H) y1 = SS_H - 1;
    float ia = 1.0f / area;
    for (int py = y0; py <= y1; py++) {
        float fy = py + 0.5f;
        for (int px = x0; px <= x1; px++) {
            float fx = px + 0.5f;
            float w0 = ((sx[1]-fx)*(sy[2]-fy) - (sy[1]-fy)*(sx[2]-fx)) * ia;
            float w1 = ((sx[2]-fx)*(sy[0]-fy) - (sy[2]-fy)*(sx[0]-fx)) * ia;
            float w2 = 1 - w0 - w1;
            if (w0 < -1e-5f || w1 < -1e-5f || w2 < -1e-5f) continue;
            float izp = w0*iz[0] + w1*iz[1] + w2*iz[2];
            float depth = 1.0f / izp;
            int idx = py * SS_W + px;
            if (depth >= g_r.z[idx]) continue;
            g_r.z[idx] = depth;
            g_r.oid[idx] = tr->oid;
            g_r.mat[idx] = tr->mat;
            float p0 = w0*iz[0]*depth, p1 = w1*iz[1]*depth, p2 = w2*iz[2]*depth;
            Vec3 wp = v3(p0*v[0].w.x + p1*v[1].w.x + p2*v[2].w.x,
                         p0*v[0].w.y + p1*v[1].w.y + p2*v[2].w.y,
                         p0*v[0].w.z + p1*v[1].w.z + p2*v[2].w.z);
            Vec3 n = vnorm(v3(p0*v[0].n.x + p1*v[1].n.x + p2*v[2].n.x,
                              p0*v[0].n.y + p1*v[1].n.y + p2*v[2].n.y,
                              p0*v[0].n.z + p1*v[1].n.z + p2*v[2].n.z));
            shade_px(idx, tr, wp, n, depth, cam);
        }
    }
}

static CVert to_cam(const Camera *cam, Vec3 w, Vec3 n) {
    Vec3 d = vsub(w, cam->pos);
    return (CVert){ v3(vdot(d, cam->right), vdot(d, cam->up), vdot(d, cam->fwd)), w, n };
}
static CVert lerp_cv(CVert a, CVert b, float t) {
    return (CVert){ vadd(a.c, vmul(vsub(b.c, a.c), t)), vadd(a.w, vmul(vsub(b.w, a.w), t)),
                    vadd(a.n, vmul(vsub(b.n, a.n), t)) };
}

static void sky_px(int px, int py, const Camera *cam) {
    const ArenaDef *ar = &ARENAS[g_arena];
    float u = ((px + 0.5f) / SS - SCR_W * 0.5f) / FOCAL, v = (SCR_H * 0.5f - (py + 0.5f) / SS) / FOCAL;
    Vec3 dir = vnorm(vadd(cam->fwd, vadd(vmul(cam->right, u), vmul(cam->up, v))));
    float t = fmaxf(0.0f, fminf(1.0f, dir.z * 2.2f));
    float r = ar->sky_hor.r + (ar->sky_top.r - ar->sky_hor.r) * t;
    float g = ar->sky_hor.g + (ar->sky_top.g - ar->sky_hor.g) * t;
    float b = ar->sky_hor.b + (ar->sky_top.b - ar->sky_hor.b) * t;
    if (!ar->indoor) {
        float cl = fbm2(dir.x / (dir.z + 0.3f) * 3.0f, dir.y / (dir.z + 0.3f) * 3.0f);
        if (cl > 0.55f) { float k = fminf(1.0f, (cl - 0.55f) * 4.0f) * 0.6f; r += (240 - r) * k; g += (240 - g) * k; b += (240 - b) * k; }
        float sd = vdot(dir, g_sun);
        if (sd > 0.995f) { r = 255; g = 250; b = 220; }
    }
    int idx = py * SS_W + px;
    g_r.rgb[idx*3] = r; g_r.rgb[idx*3+1] = g; g_r.rgb[idx*3+2] = b;
}

static void render_view(const Camera *cam) {
    for (int i = 0; i < SS_W * SS_H; i++) { g_r.z[i] = 1e9f; g_r.oid[i] = 255; g_r.mat[i] = MAT_SKY; }
    for (int py = 0; py < SS_H; py++)
        for (int px = 0; px < SS_W; px++) sky_px(px, py, cam);
    for (int t = 0; t < g_ntris; t++) {
        const Tri *tr = &g_tris[t];
        CVert in[3] = { to_cam(cam, tr->v0, tr->n0), to_cam(cam, tr->v1, tr->n1), to_cam(cam, tr->v2, tr->n2) };
        /* Back-face cull (keep thin double-sided stuff visible from the front only) */
        Vec3 d = vsub(tr->v0, cam->pos);
        if (vdot(d, tr->fn) > 0.0f) continue;
        /* Clip against the near plane */
        CVert out[4]; int no = 0;
        for (int k = 0; k < 3; k++) {
            CVert a = in[k], b = in[(k + 1) % 3];
            int ain = a.c.z >= NEAR_Z, bin = b.c.z >= NEAR_Z;
            if (ain) out[no++] = a;
            if (ain != bin) out[no++] = lerp_cv(a, b, (NEAR_Z - a.c.z) / (b.c.z - a.c.z));
        }
        if (no < 3) continue;
        CVert t0[3] = { out[0], out[1], out[2] };
        raster_tri(cam, tr, t0);
        if (no == 4) { CVert t1[3] = { out[0], out[2], out[3] }; raster_tri(cam, tr, t1); }
    }
    /* SSAO + ink outlines */
    static float tmp[SS_W * SS_H * 3];
    memcpy(tmp, g_r.rgb, sizeof(tmp));
    static const int adx[8] = { -4, 4, 0, 0, -6, 6, -6, 6 }, ady[8] = { 0, 0, -4, 4, -6, -6, 6, 6 };
    for (int py = 1; py < SS_H - 1; py++)
        for (int px = 1; px < SS_W - 1; px++) {
            int idx = py * SS_W + px;
            float zc = g_r.z[idx];
            if (zc >= 1e8f) continue;
            int occ = 0;
            for (int k = 0; k < 8; k++) {
                int nx = px + adx[k], ny = py + ady[k];
                if (nx < 0 || ny < 0 || nx >= SS_W || ny >= SS_H) continue;
                float dz = zc - g_r.z[ny * SS_W + nx];
                if (dz > 0.06f * zc && dz < 0.5f * zc) occ++;
            }
            float mul = 1.0f - 0.045f * occ;
            float zl = g_r.z[idx-1], zr = g_r.z[idx+1], zu = g_r.z[idx-SS_W], zd = g_r.z[idx+SS_W];
            float th = 0.12f * zc;
            int edge = (zl - zc > th) || (zr - zc > th) || (zu - zc > th) || (zd - zc > th);
            uint8_t o = g_r.oid[idx];
            if (!edge && o) {
                if ((g_r.oid[idx-1] != o && zc <= zl) || (g_r.oid[idx+1] != o && zc <= zr) ||
                    (g_r.oid[idx-SS_W] != o && zc <= zu) || (g_r.oid[idx+SS_W] != o && zc <= zd)) edge = 1;
            }
            if (edge) mul *= 0.5f;
            tmp[idx*3] *= mul; tmp[idx*3+1] *= mul; tmp[idx*3+2] *= mul;
        }
    for (int py = 0; py < SCR_H; py++)
        for (int px = 0; px < SCR_W; px++) {
            float c[3] = { 0, 0, 0 };
            for (int sy = 0; sy < SS; sy++)
                for (int sx = 0; sx < SS; sx++) {
                    int si = (py * SS + sy) * SS_W + px * SS + sx;
                    for (int k = 0; k < 3; k++) c[k] += tmp[si*3+k];
                }
            g_r.pref[py * SCR_W + px] = PAL_PREF[g_arena][g_r.mat[(py * SS) * SS_W + px * SS]];
            for (int k = 0; k < 3; k++) {
                int v = (int)(c[k] / (SS * SS) + 0.5f);
                g_r.fb[(py * SCR_W + px) * 3 + k] = (uint8_t)(v > 255 ? 255 : v);
            }
        }
    for (int py = 0; py < SCR_H; py++)
        for (int px = 0; px < SCR_W; px++) {
            int xm = px ? px - 1 : 0, xp = px < SCR_W - 1 ? px + 1 : px;
            int ym = py ? py - 1 : 0, yp = py < SCR_H - 1 ? py + 1 : py;
            float g = 0;
            for (int k = 0; k < 3; k++) {
                g += fabsf((float)g_r.fb[(py*SCR_W+xp)*3+k] - g_r.fb[(py*SCR_W+xm)*3+k]);
                g += fabsf((float)g_r.fb[(yp*SCR_W+px)*3+k] - g_r.fb[(ym*SCR_W+px)*3+k]);
            }
            g_r.grad[py * SCR_W + px] = g / 6.0f;
        }
}

/* =========================================================================
 * TILE ENCODER (per-tile best of 4 palettes, gradient-aware dither, dedupe)
 * ========================================================================= */
static inline int cdist(int r0, int g0, int b0, RGB c) {
    int rm = (r0 + c.r) >> 1, dr = r0 - c.r, dg = g0 - c.g, db = b0 - c.b;
    return (((512 + rm) * dr * dr) >> 8) + 4 * dg * dg + (((767 - rm) * db * db) >> 8);
}

static uint8_t g_tiles[MAX_TILES][16];
static int g_ntiles;
#define HT (1 << 16)
static int g_ht[HT];

static int intern(const uint8_t chr[16]) {
    uint32_t h = 2166136261u;
    for (int i = 0; i < 16; i++) { h ^= chr[i]; h *= 16777619u; }
    uint32_t s = h & (HT - 1);
    while (g_ht[s] >= 0) {
        if (!memcmp(g_tiles[g_ht[s]], chr, 16)) return g_ht[s];
        s = (s + 1) & (HT - 1);
    }
    if (g_ntiles >= MAX_TILES) { fprintf(stderr, "FATAL: arena tile budget exceeded\n"); exit(1); }
    memcpy(g_tiles[g_ntiles], chr, 16);
    g_ht[s] = g_ntiles;
    return g_ntiles++;
}

static void encode_view(uint16_t *tid, uint8_t *tpal, uint8_t *preview) {
    const uint8_t *pal = ARENAS[g_arena].pal;
    RGB bp[4][4];
    for (int p = 0; p < 4; p++) for (int c = 0; c < 4; c++) bp[p][c] = NES_PAL[pal[p*4 + c] & 0x3F];
    for (int ty = 0; ty < TH; ty++)
        for (int tx = 0; tx < TW; tx++) {
            int best_p = 0; int64_t best_e = INT64_MAX; uint8_t best[64];
            int votes[16] = { 0 }, pref = 0;
            for (int ly = 0; ly < 8; ly++)
                for (int lx = 0; lx < 8; lx++) votes[g_r.pref[(ty*8 + ly) * SCR_W + tx*8 + lx]]++;
            for (int p = 1; p < 16; p++) if (votes[p] > votes[pref]) pref = p;
            for (int p = 0; p < 4; p++) {
                uint8_t cur[64]; int64_t e = 0;
                for (int ly = 0; ly < 8; ly++)
                    for (int lx = 0; lx < 8; lx++) {
                        int px = tx * 8 + lx, py = ty * 8 + ly, pi = py * SCR_W + px;
                        int r0 = g_r.fb[pi*3], g0 = g_r.fb[pi*3+1], b0 = g_r.fb[pi*3+2];
                        float damp = 12.0f + fminf(12.0f, g_r.grad[pi] * 0.45f);
                        int bv = (int)(BAYER4[py & 3][px & 3] * damp);
                        int r = r0 + bv, g = g0 + bv, b = b0 + bv;
                        r = r < 0 ? 0 : r > 255 ? 255 : r; g = g < 0 ? 0 : g > 255 ? 255 : g; b = b < 0 ? 0 : b > 255 ? 255 : b;
                        int bc = 0, bd = 1 << 30;
                        for (int c = 0; c < 4; c++) { int d = cdist(r, g, b, bp[p][c]); if (d < bd) { bd = d; bc = c; } }
                        cur[ly*8 + lx] = (uint8_t)bc;
                        e += cdist(r0, g0, b0, bp[p][bc]);
                    }
                if (!(pref & (1 << p))) e = (int64_t)(e * PAL_PENALTY);
                if (e < best_e) { best_e = e; best_p = p; memcpy(best, cur, 64); }
            }
            uint8_t chr[16];
            for (int row = 0; row < 8; row++) {
                uint8_t p0 = 0, p1 = 0;
                for (int col = 0; col < 8; col++) {
                    uint8_t v = best[row*8 + col];
                    p0 = (uint8_t)((p0 << 1) | (v & 1)); p1 = (uint8_t)((p1 << 1) | (v >> 1));
                }
                chr[row] = p0; chr[row + 8] = p1;
            }
            int t = ty * TW + tx;
            tid[t] = (uint16_t)intern(chr);
            tpal[t] = (uint8_t)best_p;
            for (int ly = 0; ly < 8; ly++)
                for (int lx = 0; lx < 8; lx++) {
                    RGB c = bp[best_p][best[ly*8 + lx]];
                    int pi = ((ty*8 + ly) * SCR_W + tx*8 + lx) * 3;
                    preview[pi] = c.r; preview[pi+1] = c.g; preview[pi+2] = c.b;
                }
        }
}

static void save_ppm(const char *path, const uint8_t *rgb) {
    FILE *f = fopen(path, "wb");
    fprintf(f, "P6\n%d %d\n255\n", SCR_W, SCR_H);
    fwrite(rgb, 1, SCR_W * SCR_H * 3, f);
    fclose(f);
}

/* =========================================================================
 * MAIN
 * ========================================================================= */
static Vec3 enode_pos(int n, int exposed) {
    int er = n / 3, c = n % 3;
    float x = COL_X[c], y = EROW_Y[er];
    if (exposed) x += (c == 2) ? -EXPOSE_DX : EXPOSE_DX;
    return v3(x, y, ground_z(x, y));
}

int main(void) {
    printf("=== TITANS OF WAR: arena renderer ===\n");
    FILE *js = fopen("gen/arenas.json", "w");
    fprintf(js, "{\"focal\": %.1f, \"enemy_h\": %.2f, \"arenas\": [\n", FOCAL, ENEMY_H);
    static uint8_t preview[SCR_W * SCR_H * 3];
    for (int a = 0; a < NUM_ARENAS; a++) {
        g_arena = a; g_ntris = 0; g_oid = 1;
        if (a == 0) build_tomb(); else if (a == 1) build_desert(); else build_mountain();
        build_cover();
        build_shadow_map();
        memset(g_ht, -1, sizeof(g_ht));
        g_ntiles = 0;
        uint8_t black[16] = { 0 };
        intern(black);

        char path[128];
        snprintf(path, sizeof(path), "gen/arena%d_views.bin", a);
        FILE *vf = fopen(path, "wb");
        fprintf(js, "%s {\"name\": \"%s\", \"pal\": [", a ? "," : "", ARENAS[a].name);
        for (int i = 0; i < 16; i++) fprintf(js, "%d%s", ARENAS[a].pal[i], i < 15 ? "," : "");
        fprintf(js, "], \"views\": [\n");
        for (int v = 0; v < NUM_VIEWS; v++) {
            int row = v / NUM_COLS, col = v % NUM_COLS;
            Camera cam = camera_for(row, col);
            render_view(&cam);
            uint16_t tid[NTILES]; uint8_t tpal[NTILES];
            encode_view(tid, tpal, preview);
            fwrite(tid, 2, NTILES, vf);
            fwrite(tpal, 1, NTILES, vf);
            snprintf(path, sizeof(path), "gen/arena%d_view%d.ppm", a, v);
            save_ppm(path, preview);

            /* Enemy node projections: behind cover (crouched) and exposed (standing) */
            fprintf(js, "%s  {\"nodes\": [", v ? "," : "");
            for (int n = 0; n < NUM_ENODES; n++) {
                float hx, hy, fx, fy, nx, ny, mx, my, tx, ty;
                Vec3 e = enode_pos(n, 1);
                project(&cam, e, &fx, &fy);
                float dz = project(&cam, vadd(e, v3(0, 0, ENEMY_H)), &hx, &hy);
                Vec3 cv = enode_pos(n, 0);
                project(&cam, cv, &nx, &ny);
                project(&cam, vadd(cv, v3(0, 0, ENEMY_H)), &mx, &my);
                /* Cover top: front edge of the cover piece, 1 m up (crouched heads show above it) */
                project(&cam, v3(cv.x, cv.y - 1.45f, ground_z(cv.x, cv.y - 1.0f) + 1.0f), &tx, &ty);
                fprintf(js, "%s{\"ex\":%.1f,\"ey\":%.1f,\"eh\":%.1f,\"nx\":%.1f,\"ny\":%.1f,\"nh\":%.1f,\"cy\":%.1f,\"d\":%.2f,\"eo\":%d,\"path\":[",
                        n ? "," : "", fx, fy, fy - hy, nx, ny, ny - my, ty, dz, occlusion_line(&cam, e));
                /* Charge path: from the exposed spot to just in front of the player */
                Vec3 goal = v3(COL_X[col] + 0.2f, ROW_Y[row] + 2.6f, ground_z(COL_X[col], ROW_Y[row] + 2.6f));
                for (int s = 0; s < CHARGE_STEPS; s++) {
                    float t = (float)(s + 1) / CHARGE_STEPS;
                    Vec3 p = vadd(e, vmul(vsub(goal, e), t));
                    p.z = ground_z(p.x, p.y);
                    float px_, py_, qx, qy;
                    project(&cam, p, &px_, &py_);
                    project(&cam, vadd(p, v3(0, 0, ENEMY_H)), &qx, &qy);
                    fprintf(js, "%s[%.1f,%.1f,%.1f,%d]", s ? "," : "", px_, py_, py_ - qy, occlusion_line(&cam, p));
                }
                fprintf(js, "]}");
            }
            fprintf(js, "]}\n");
        }
        fclose(vf);
        fprintf(js, " ], \"ntiles\": %d}\n", g_ntiles);
        snprintf(path, sizeof(path), "gen/arena%d_tiles.bin", a);
        FILE *tf = fopen(path, "wb");
        fwrite(g_tiles, 16, g_ntiles, tf);
        fclose(tf);
        printf("  Arena %d (%s): %d tris, %d unique tiles over %d views\n", a, ARENAS[a].name, g_ntris, g_ntiles, NUM_VIEWS);
    }
    fprintf(js, "]}\n");
    fclose(js);
    return 0;
}
