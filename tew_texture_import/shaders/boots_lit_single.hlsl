// Boots, STEM test route (TEX-OI-54, route a): Sebastian's boots from a painted sheet.
// Program: lppalbedocharacterwithspec_onlyvmtrs (the plain program). The boots decl has no
// sssprogram, so this is the one-output program; no stock draw uses it (shoes_findings s.3).
// Slots (same as the clothes shader): t8 transmissionmap (decl -> boots sheet),
// t10 lightprepasslightbuffer, t11 lightprepassspecularbuffer.
// cb0: renderpositiontoviewtexture at offset 48.
// Output: SV_Target0 only, the plain program has one render target.
cbuffer constantBufferP : register(b0)
{
    float4 virtualmapping;
    float4 lodbiasscale;
    float4 scorchcolor;
    float4 renderpositiontoviewtexture;
};
Texture2D    boots     : register(t8);
SamplerState boots_s   : register(s8);
Texture2D    lightbuf  : register(t10);
SamplerState lightbuf_s : register(s10);
Texture2D    specbuf   : register(t11);
SamplerState specbuf_s : register(s11);

static const float ALBEDO_GAIN = 1.0;   // leather brightness
static const float SPEC_GAIN   = 0.0;   // leather shine (0 = matte until tuned in game)

float4 main(float4 t0 : TEXCOORD0, float4 t1 : TEXCOORD1, float4 t2 : TEXCOORD2,
            float4 t4 : TEXCOORD4, float4 pos : SV_Position) : SV_Target0
{
    float3 a = boots.Sample(boots_s, t0.xy).rgb;
    a = a * a * ALBEDO_GAIN;                       // shipped shaders square texture colour
    float2 suv = pos.xy * renderpositiontoviewtexture.zw + renderpositiontoviewtexture.xy;
    float3 light = lightbuf.SampleLevel(lightbuf_s, suv, 0).rgb;
    float3 spec  = specbuf.SampleLevel(specbuf_s, suv, 0).rgb * SPEC_GAIN;
    return float4(a * light + spec, 1.0);
}
