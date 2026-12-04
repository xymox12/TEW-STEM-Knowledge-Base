// Tweed for Sebastian's clothes.
// Program: lppalbedocharacterwithspec_onlyvmtrs_outputseparatespecular
// (SSS materials are drawn with the _outputseparatespecular variant; only our
// patched clothes decl uses _onlyvmtrs, so this is per-clothes).
// Slots (from its .shaderbin2): t8 transmissionmap (decl -> tweed),
// t10 lightprepasslightbuffer, t11 lightprepassspecularbuffer.
// cb: constantBufferP, renderpositiontoviewtexture at offset 48.
// Outputs: o0 = diffuse colour (blurred by the stock ssssskin pass),
//          o1 = separate specular (added back by ssssskin as separatespecularrt).
cbuffer constantBufferP : register(b0)
{
    float4 virtualmapping;
    float4 lodbiasscale;
    float4 scorchcolor;
    float4 renderpositiontoviewtexture;
};
Texture2D    tweed      : register(t8);
SamplerState tweed_s    : register(s8);
Texture2D    lightbuf   : register(t10);
SamplerState lightbuf_s : register(s10);
Texture2D    specbuf    : register(t11);
SamplerState specbuf_s  : register(s11);

static const float ALBEDO_GAIN = 1.0;   // cloth brightness
static const float SPEC_GAIN   = 0.0;   // cloth shine (0 = matte). 0.15 and 0.06 looked plastic; 0 confirmed in-game 2026-11-28

struct PSOut { float4 c : SV_Target0; float4 s : SV_Target1; };

PSOut main(float4 t0 : TEXCOORD0, float4 t1 : TEXCOORD1, float4 t2 : TEXCOORD2,
           float4 t4 : TEXCOORD4, float4 pos : SV_Position)
{
    float3 a = tweed.Sample(tweed_s, t0.xy).rgb;
    a = a * a * ALBEDO_GAIN;                       // shipped shaders square texture colour
    float2 suv = pos.xy * renderpositiontoviewtexture.zw + renderpositiontoviewtexture.xy;
    float3 light = lightbuf.SampleLevel(lightbuf_s, suv, 0).rgb;
    float3 spec  = specbuf.SampleLevel(specbuf_s, suv, 0).rgb * SPEC_GAIN;
    PSOut o;
    o.c = float4(a * light, 1.0);
    o.s = float4(spec, 0.0);
    return o;
}
