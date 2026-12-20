Shader "Holobot/FrostedGlassUI"
{
    Properties
    {
        [PerRendererData] _MainTex ("Sprite Texture", 2D) = "white" {}
        _Color ("Tint", Color) = (0.97, 0.99, 1.0, 0.84)
        _BlurRadius ("Blur Radius", Range(0.0, 10.0)) = 3.6
        _FrostMix ("Frost Mix", Range(0.0, 1.0)) = 0.80

        _StencilComp ("Stencil Comparison", Float) = 8
        _Stencil ("Stencil ID", Float) = 0
        _StencilOp ("Stencil Operation", Float) = 0
        _StencilWriteMask ("Stencil Write Mask", Float) = 255
        _StencilReadMask ("Stencil Read Mask", Float) = 255
        _CullMode ("Cull Mode", Float) = 0
        _ColorMask ("Color Mask", Float) = 15
        _ClipRect ("Clip Rect", vector) = (-32767, -32767, 32767, 32767)
        [Toggle(UNITY_UI_ALPHACLIP)] _UseUIAlphaClip ("Use Alpha Clip", Float) = 0
    }

    SubShader
    {
        Tags
        {
            "Queue" = "Transparent"
            "IgnoreProjector" = "True"
            "RenderType" = "Transparent"
            "PreviewType" = "Plane"
            "CanUseSpriteAtlas" = "True"
        }

        Stencil
        {
            Ref [_Stencil]
            Comp [_StencilComp]
            Pass [_StencilOp]
            ReadMask [_StencilReadMask]
            WriteMask [_StencilWriteMask]
        }

        Cull Off
        Lighting Off
        ZWrite Off
        ZTest [unity_GUIZTestMode]
        Blend SrcAlpha OneMinusSrcAlpha
        ColorMask [_ColorMask]

        GrabPass { "_HoloGrabTex" }

        Pass
        {
            Name "FrostedGlass"
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 2.0

            #include "UnityCG.cginc"
            #include "UnityUI.cginc"

            #pragma multi_compile_local _ UNITY_UI_CLIP_RECT
            #pragma multi_compile_local _ UNITY_UI_ALPHACLIP

            struct appdata_t
            {
                float4 vertex   : POSITION;
                float4 color    : COLOR;
                float2 texcoord : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct v2f
            {
                float4 vertex        : SV_POSITION;
                fixed4 color         : COLOR;
                float2 texcoord      : TEXCOORD0;
                float4 worldPosition : TEXCOORD1;
                float4 grabPos       : TEXCOORD2;
                UNITY_VERTEX_OUTPUT_STEREO
            };

            sampler2D _MainTex;
            fixed4 _Color;
            fixed4 _TextureSampleAdd;
            float4 _ClipRect;
            float4 _MainTex_ST;

            sampler2D _HoloGrabTex;
            float4 _HoloGrabTex_TexelSize;
            float _BlurRadius;
            float _FrostMix;

            v2f vert(appdata_t v)
            {
                v2f OUT;
                UNITY_SETUP_INSTANCE_ID(v);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(OUT);
                OUT.worldPosition = v.vertex;
                OUT.vertex = UnityObjectToClipPos(OUT.worldPosition);
                OUT.texcoord = TRANSFORM_TEX(v.texcoord, _MainTex);
                OUT.grabPos = ComputeGrabScreenPos(OUT.vertex);
                OUT.color = v.color * _Color;
                return OUT;
            }

            fixed4 frag(v2f IN) : SV_Target
            {
                half4 spriteSample = (tex2D(_MainTex, IN.texcoord) + _TextureSampleAdd);
                float maskAlpha = spriteSample.a * IN.color.a;

                #ifdef UNITY_UI_CLIP_RECT
                maskAlpha *= UnityGet2DClipping(IN.worldPosition.xy, _ClipRect);
                #endif

                #ifdef UNITY_UI_ALPHACLIP
                clip(maskAlpha - 0.001);
                #endif

                float2 grabUV = IN.grabPos.xy / max(IN.grabPos.w, 0.0001);
                float2 stepUV = _HoloGrabTex_TexelSize.xy * _BlurRadius;

                // 13-tap symmetric frosted-glass kernel (center + inner ring + outer ring)
                half3 blurred = tex2D(_HoloGrabTex, grabUV).rgb * 0.20;

                blurred += tex2D(_HoloGrabTex, grabUV + float2( 1.0,  0.0) * stepUV).rgb * 0.10;
                blurred += tex2D(_HoloGrabTex, grabUV + float2(-1.0,  0.0) * stepUV).rgb * 0.10;
                blurred += tex2D(_HoloGrabTex, grabUV + float2( 0.0,  1.0) * stepUV).rgb * 0.10;
                blurred += tex2D(_HoloGrabTex, grabUV + float2( 0.0, -1.0) * stepUV).rgb * 0.10;

                blurred += tex2D(_HoloGrabTex, grabUV + float2( 0.85,  0.85) * stepUV * 1.6).rgb * 0.06;
                blurred += tex2D(_HoloGrabTex, grabUV + float2(-0.85,  0.85) * stepUV * 1.6).rgb * 0.06;
                blurred += tex2D(_HoloGrabTex, grabUV + float2( 0.85, -0.85) * stepUV * 1.6).rgb * 0.06;
                blurred += tex2D(_HoloGrabTex, grabUV + float2(-0.85, -0.85) * stepUV * 1.6).rgb * 0.06;

                blurred += tex2D(_HoloGrabTex, grabUV + float2( 2.2,  0.0) * stepUV).rgb * 0.04;
                blurred += tex2D(_HoloGrabTex, grabUV + float2(-2.2,  0.0) * stepUV).rgb * 0.04;
                blurred += tex2D(_HoloGrabTex, grabUV + float2( 0.0,  2.2) * stepUV).rgb * 0.04;
                blurred += tex2D(_HoloGrabTex, grabUV + float2( 0.0, -2.2) * stepUV).rgb * 0.04;

                // Blend blurred background with frosted ice-white tint and specular border luminance
                half3 frostTint = IN.color.rgb * spriteSample.rgb;
                half rimBoost = saturate((spriteSample.r - 0.96) * 25.0) * 0.12;
                half3 finalRGB = saturate(lerp(blurred, frostTint, saturate(_FrostMix * IN.color.a + 0.18)) + rimBoost);

                // Since GrabPass already composited the background into finalRGB, output crisp mask edge alpha
                float edgeAlpha = saturate(spriteSample.a * saturate(IN.color.a * 1.22));
                #ifdef UNITY_UI_CLIP_RECT
                edgeAlpha *= UnityGet2DClipping(IN.worldPosition.xy, _ClipRect);
                #endif

                return fixed4(finalRGB, edgeAlpha);
            }
            ENDCG
        }
    }
}
