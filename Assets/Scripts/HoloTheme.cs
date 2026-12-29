using System;
using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace Holobot
{
    /// <summary>
    /// Concept B ("Holo-Aero Frosted Glass + Cerulean Stage Well") visual tokens,
    /// procedural 9-sliced anti-aliased SDF sprites, frosted blur material, and TMP font setup.
    /// </summary>
    public sealed class HoloTheme : IDisposable
    {
        public static Color Hex(string s, float alpha = 1f)
        {
            int rgb = Convert.ToInt32(s.Substring(1), 16);
            return new Color(((rgb >> 16) & 0xFF) / 255f, ((rgb >> 8) & 0xFF) / 255f, (rgb & 0xFF) / 255f, alpha);
        }

        // Theme 01 ("Holo-Prism Stage") + Layout 05 ("Crystal Air Full-Bleed") Palette Tokens
        public static readonly Color
            SkyAtmosphereOverlay = new Color(0.08f, 0.34f, 0.62f, 0.72f),
            GlassPanelTint       = new Color(0.97f, 0.992f, 1.00f, 0.88f),
            GlassHeaderTint      = new Color(0.975f, 0.994f, 1.00f, 0.90f),
            GlassModalTint       = new Color(0.978f, 0.995f, 1.00f, 0.94f),
            GlassShadowColor     = new Color(0.025f, 0.20f, 0.40f, 0.24f),
            ModalBackdropColor   = new Color(0.03f, 0.14f, 0.28f, 0.48f),

            PlaymatWellTint      = new Color(0.11f, 0.44f, 0.72f, 0.46f),
            PlaymatDivider       = new Color(0.80f, 0.95f, 1.00f, 0.72f),
            SlotIdleColor        = new Color(0.84f, 0.96f, 1.00f, 0.38f),
            SlotDropColor        = new Color(0.16f, 0.86f, 1.00f, 0.94f),

            InkPrimary           = Hex("#0F2942"),
            InkSecondary         = Hex("#486989"),
            InkMuted             = Hex("#7393B0"),
            InkOnDark            = Hex("#F4FAFF"),
            InkSubtleOnDark      = Hex("#B8E3FF"),

            SkyPrimary           = Hex("#0EA5E9"),
            SkyDeep              = Hex("#0284C7"),
            SkyBright            = Hex("#38BDF8"),
            SkyBadgeFill         = new Color(0.055f, 0.647f, 0.914f, 0.15f),
            SkyCardSelectedFill  = new Color(0.055f, 0.647f, 0.914f, 0.20f),

            ButtonNeutralFill    = new Color(0.945f, 0.975f, 1.00f, 0.92f),
            ButtonNeutralHover   = new Color(0.86f, 0.945f, 1.00f, 0.98f),
            ButtonNeutralBorder  = new Color(0.54f, 0.78f, 0.95f, 0.48f),

            ButtonPrimaryFill    = Hex("#0EA5E9"),
            ButtonPrimaryHover   = Hex("#0284C7"),
            ButtonWarmFill       = Hex("#F59E0B"),
            ButtonWarmHover      = Hex("#D97706"),
            ButtonWarmBorder     = new Color(1f, 0.94f, 0.72f, 0.78f),
            ButtonConfirmFill    = Hex("#EA580C"),
            ButtonConfirmHover   = Hex("#C2410C"),
            ButtonConfirmBorder  = new Color(1f, 0.90f, 0.75f, 0.96f),

            CardStatCapsule      = new Color(0.045f, 0.145f, 0.255f, 0.88f),
            CardZonePill         = new Color(0.06f, 0.20f, 0.34f, 0.80f),
            HpGood               = Hex("#22C55E"),
            HpMid                = Hex("#F59E0B"),
            HpLow                = Hex("#EF4444"),

            AuraEligible         = Hex("#00D4FF"),
            AuraSelected         = Hex("#FFB020"),
            RestedBadgeFill      = Hex("#F59E0B"),

            PipActive            = Hex("#38BDF8"),
            PipInactive          = new Color(0.04f, 0.14f, 0.25f, 0.48f);

        public Sprite PanelGlass { get; private set; }
        public Sprite PanelShadow { get; private set; }
        public Sprite PlaymatWell { get; private set; }
        public Sprite RoundedBox { get; private set; }
        public Sprite RoundedOutline { get; private set; }
        public Sprite Pill { get; private set; }
        public Sprite PillOutline { get; private set; }
        public Sprite ButtonCapsule { get; private set; }
        public Sprite ButtonCapsuleRim { get; private set; }
        public Sprite RoundMedallion { get; private set; }
        public Sprite RoundMedallionRim { get; private set; }
        public Sprite CardAura { get; private set; }
        public Sprite GlowOrb { get; private set; }
        public Sprite CrystalPip { get; private set; }
        public Sprite LogoMark { get; private set; }

        public Material FrostedMaterial { get; private set; }
        public Material FrostedModalMaterial { get; private set; }
        public Material WaveAuraMaterial { get; private set; }
        public TMP_FontAsset PrimaryFont { get; private set; }

        readonly List<UnityEngine.Object> ownedObjects = new List<UnityEngine.Object>();
        readonly Dictionary<Texture2D, Sprite> spriteCache = new Dictionary<Texture2D, Sprite>();

        TMP_FontAsset baseTmpFont;
        TMP_FontAsset osUiFallbackFont;
        TMP_FontAsset osSymbolFallbackFont;
        TMP_FontAsset osJpFallbackFont;
        TMP_FontAsset osJpBoldFallbackFont;
        TMP_FontAsset osTcFallbackFont;
        TMP_FontAsset osTcBoldFallbackFont;
        readonly List<TMP_FontAsset> regularFontVariants = new List<TMP_FontAsset>();
        readonly List<TMP_FontAsset> boldFontVariants = new List<TMP_FontAsset>();

        public HoloTheme()
        {
            BuildFonts();
            BuildMaterials();
            BuildSprites();
        }

        void BuildFonts()
        {
            baseTmpFont = TMP_Settings.defaultFontAsset;
            if (baseTmpFont == null)
                baseTmpFont = Resources.Load<TMP_FontAsset>("Fonts & Materials/LiberationSans SDF");

            // OS DynamicOS fallbacks so Unicode symbols (▸, ✓, ·, ×, →, ↑, −, •, ›, ↻), Japanese, and Traditional Chinese glyphs render crisply with zero warnings.
            osUiFallbackFont = CreateSystemTmpFont(
                ("Segoe UI", "Regular"), ("Arial", "Regular"));
            osSymbolFallbackFont = CreateSystemTmpFont(
                ("Segoe UI Symbol", "Regular"), ("Segoe UI Historic", "Regular"));
            osJpFallbackFont = CreateSystemTmpFont(
                ("Yu Gothic UI", "Regular"), ("Meiryo", "Regular"), ("Noto Sans JP", "Regular"), ("MS Gothic", "Regular"));
            osJpBoldFallbackFont = CreateSystemTmpFont(
                ("Yu Gothic UI", "Bold"), ("Yu Gothic", "Bold"), ("Meiryo", "Bold"), ("Noto Sans JP", "Bold"));
            osTcFallbackFont = CreateSystemTmpFont(
                ("Microsoft JhengHei UI", "Regular"), ("Microsoft JhengHei", "Regular"), ("Noto Sans TC", "Regular"), ("PMingLiU", "Regular"));
            osTcBoldFallbackFont = CreateSystemTmpFont(
                ("Microsoft JhengHei UI", "Bold"), ("Microsoft JhengHei", "Bold"), ("Noto Sans TC", "Bold"));

            // Primary UI typeface: Plus Jakarta Sans (bundled SIL OFL TTFs in Assets/Resources/Fonts/)
            TMP_FontAsset pjsMedium = CreateResourceTmpFont("Fonts/PlusJakartaSans-Medium");
            TMP_FontAsset pjsBold = CreateResourceTmpFont("Fonts/PlusJakartaSans-Bold");
            TMP_FontAsset pjsMediumItalic = CreateResourceTmpFont("Fonts/PlusJakartaSans-MediumItalic");
            TMP_FontAsset pjsBoldItalic = CreateResourceTmpFont("Fonts/PlusJakartaSans-BoldItalic");

            regularFontVariants.Clear();
            boldFontVariants.Clear();
            if (pjsMedium != null)
            {
                PrimaryFont = pjsMedium;
                regularFontVariants.Add(pjsMedium);
                if (pjsMediumItalic != null) regularFontVariants.Add(pjsMediumItalic);
                if (pjsBold != null) boldFontVariants.Add(pjsBold);
                if (pjsBoldItalic != null) boldFontVariants.Add(pjsBoldItalic);

                ApplyLanguageFontOrder(HoloLoc.Current);

                if (PrimaryFont.fontWeightTable != null && PrimaryFont.fontWeightTable.Length > 7)
                {
                    PrimaryFont.fontWeightTable[4] = new TMP_FontWeightPair
                    {
                        regularTypeface = pjsMedium,
                        italicTypeface = pjsMediumItalic != null ? pjsMediumItalic : pjsMedium,
                    };
                    if (pjsBold != null)
                    {
                        PrimaryFont.fontWeightTable[7] = new TMP_FontWeightPair
                        {
                            regularTypeface = pjsBold,
                            italicTypeface = pjsBoldItalic != null ? pjsBoldItalic : pjsBold,
                        };
                    }
                }
                return;
            }

            // Graceful fallback if bundled TTF resources are unavailable
            TMP_FontAsset fallbackPrimary = osUiFallbackFont;
            if (fallbackPrimary == null)
            {
                Font builtin = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
                if (builtin != null)
                {
                    fallbackPrimary = TMP_FontAsset.CreateFontAsset(builtin);
                    if (fallbackPrimary != null)
                    {
                        fallbackPrimary.atlasPopulationMode = AtlasPopulationMode.Dynamic;
                        ownedObjects.Add(fallbackPrimary);
                    }
                }
            }

            if (fallbackPrimary != null)
            {
                PrimaryFont = fallbackPrimary;
                regularFontVariants.Add(PrimaryFont);
                ApplyLanguageFontOrder(HoloLoc.Current);
            }
            else
            {
                PrimaryFont = baseTmpFont;
            }
        }

        /// <summary>
        /// Prioritizes the matching CJK OS fallback (Japanese vs Traditional Chinese, Regular vs native Bold)
        /// so shared Han characters render with crisp, authentic regional glyph shapes when switching languages live.
        /// </summary>
        public void ApplyLanguageFontOrder(HoloLanguage lang)
        {
            TMP_FontAsset firstReg = lang == HoloLanguage.ZhTw ? osTcFallbackFont : osJpFallbackFont;
            TMP_FontAsset secondReg = lang == HoloLanguage.ZhTw ? osJpFallbackFont : osTcFallbackFont;
            TMP_FontAsset firstBold = lang == HoloLanguage.ZhTw ? (osTcBoldFallbackFont ?? osTcFallbackFont) : (osJpBoldFallbackFont ?? osJpFallbackFont);
            TMP_FontAsset secondBold = lang == HoloLanguage.ZhTw ? (osJpBoldFallbackFont ?? osJpFallbackFont) : (osTcBoldFallbackFont ?? osTcFallbackFont);

            for (int i = 0; i < regularFontVariants.Count; i++)
            {
                var target = regularFontVariants[i];
                if (target == null) continue;
                if (target.fallbackFontAssetTable == null)
                    target.fallbackFontAssetTable = new List<TMP_FontAsset>();
                else
                    target.fallbackFontAssetTable.Clear();

                AttachFallbacks(target, osUiFallbackFont, osSymbolFallbackFont, firstReg, secondReg, baseTmpFont);
            }

            for (int i = 0; i < boldFontVariants.Count; i++)
            {
                var target = boldFontVariants[i];
                if (target == null) continue;
                if (target.fallbackFontAssetTable == null)
                    target.fallbackFontAssetTable = new List<TMP_FontAsset>();
                else
                    target.fallbackFontAssetTable.Clear();

                AttachFallbacks(target, osUiFallbackFont, osSymbolFallbackFont, firstBold, firstReg, secondBold, secondReg, baseTmpFont);
            }
        }

        TMP_FontAsset CreateResourceTmpFont(string resourcePath)
        {
            try
            {
                Font src = Resources.Load<Font>(resourcePath);
                if (src == null) return null;
                TMP_FontAsset tmp = TMP_FontAsset.CreateFontAsset(src);
                if (tmp != null)
                {
                    tmp.atlasPopulationMode = AtlasPopulationMode.Dynamic;
                    ownedObjects.Add(tmp);
                }
                return tmp;
            }
            catch
            {
                return null;
            }
        }

        TMP_FontAsset CreateSystemTmpFont(params (string family, string style)[] candidates)
        {
            try
            {
                for (int i = 0; i < candidates.Length; i++)
                {
                    var (family, style) = candidates[i];
                    TMP_FontAsset tmp = TMP_FontAsset.CreateFontAsset(family, style, 64);
                    if (tmp != null)
                    {
                        ownedObjects.Add(tmp);
                        return tmp;
                    }
                }
            }
            catch
            {
                // Ignore if OS system font enumeration is unavailable on this platform.
            }
            return null;
        }

        static void AttachFallbacks(TMP_FontAsset target, params TMP_FontAsset[] fallbacks)
        {
            if (target == null || fallbacks == null) return;
            if (target.fallbackFontAssetTable == null)
                target.fallbackFontAssetTable = new List<TMP_FontAsset>();
            foreach (var fb in fallbacks)
            {
                if (fb != null && fb != target && !target.fallbackFontAssetTable.Contains(fb))
                    target.fallbackFontAssetTable.Add(fb);
            }
        }

        void BuildMaterials()
        {
            Shader frostShader = Resources.Load<Shader>("Shaders/FrostedGlassUI");
            if (frostShader == null)
                frostShader = Shader.Find("Holobot/FrostedGlassUI");

            if (frostShader != null && frostShader.isSupported)
            {
                FrostedMaterial = new Material(frostShader) { name = "HoloFrostedHUD" };
                FrostedMaterial.SetFloat("_BlurRadius", 3.5f);
                FrostedMaterial.SetFloat("_FrostMix", 0.80f);
                ownedObjects.Add(FrostedMaterial);

                FrostedModalMaterial = new Material(frostShader) { name = "HoloFrostedModal" };
                FrostedModalMaterial.SetFloat("_BlurRadius", 5.2f);
                FrostedModalMaterial.SetFloat("_FrostMix", 0.86f);
                ownedObjects.Add(FrostedModalMaterial);
            }

            Shader waveShader = Resources.Load<Shader>("Shaders/WaveAuraUI");
            if (waveShader == null)
                waveShader = Shader.Find("Holobot/WaveAuraUI");
            if (waveShader != null && waveShader.isSupported)
            {
                WaveAuraMaterial = new Material(waveShader) { name = "HoloWaveAura" };
                WaveAuraMaterial.SetFloat("_WaveSpeed", 2.6f);
                WaveAuraMaterial.SetFloat("_WaveStrength", 0.42f);
                ownedObjects.Add(WaveAuraMaterial);
            }
        }

        void BuildSprites()
        {
            PanelGlass        = MakeFrostedPanelSprite("PanelGlass", 96, 96, 16f, 1.8f, 22);
            PanelShadow       = MakeShadowSprite("PanelShadow", 72, 72, 18f, 12f, 26);
            PlaymatWell       = MakePlaymatWellSprite("PlaymatWell", 192, 192, 18f, 2.0f, 26);
            RoundedBox        = MakeRoundedSprite("RoundedBox", 48, 48, 9f, 0f, Color.white, Color.white, 12);
            RoundedOutline    = MakeRoundedSprite("RoundedOutline", 48, 48, 9f, 1.6f, new Color(1f, 1f, 1f, 0.24f), Color.white, 12);
            Pill              = MakeRoundedSprite("Pill", 36, 36, 17f, 0f, Color.white, Color.white, 17);
            PillOutline       = MakeRoundedSprite("PillOutline", 36, 36, 17f, 1.5f, new Color(1f, 1f, 1f, 0.85f), new Color(0.75f, 0.90f, 1f, 1f), 17);
            ButtonCapsule     = MakeTactileCapsuleSprite("ButtonCapsule", 88, 44, 21f, 22);
            ButtonCapsuleRim  = MakeTactileRimSprite("ButtonCapsuleRim", 88, 44, 21f, 1.7f, 22);
            RoundMedallion    = MakeTactileMedallionSprite("RoundMedallion", 96);
            RoundMedallionRim = MakeCircleRimSprite("RoundMedallionRim", 96, 2.4f);
            CardAura          = MakeAuraSprite("CardAuraFrame", 112, 112, 16f, 38);
            GlowOrb           = MakeGlowOrbSprite("AuraGlowOrb", 44);
            CrystalPip        = MakeCrystalPipSprite("CrystalPip", 36);
            LogoMark          = MakeLogoTriangleSprite("HoloLogoMark", 40);
        }

        static float MicroGrain(int x, int y)
        {
            int n = (x * 374761393) ^ (y * 668265263);
            n = (n ^ (n >> 13)) * 1274126177;
            n = n ^ (n >> 16);
            return ((n & 1023) / 1023f) - 0.5f;
        }

        Sprite MakeFrostedPanelSprite(string name, int w, int h, float radius, float borderThickness, int slice)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[w * h];
            Vector2 center = new Vector2((w - 1) * 0.5f, (h - 1) * 0.5f);
            Vector2 half = new Vector2(w * 0.5f - 1f, h * 0.5f - 1f);

            for (int y = 0; y < h; y++)
            {
                float ny = y / (float)(h - 1);
                for (int x = 0; x < w; x++)
                {
                    float nx = x / (float)(w - 1);
                    float dist = SdfRoundedBox(new Vector2(x, y) - center, half, radius);
                    float outerAlpha = Mathf.Clamp01(0.5f - dist);
                    if (outerAlpha <= 0f)
                    {
                        pixels[y * w + x] = Color.clear;
                        continue;
                    }

                    // Pearl-ice vertical depth + subtle diagonal satin reflection + micro crystal frost
                    float vertGrad = Mathf.Lerp(0.92f, 1.00f, ny);
                    float diagBand = Mathf.Exp(-Mathf.Pow((nx * 0.65f + (1f - ny) * 0.85f) - 0.55f, 2f) * 14f) * 0.045f;
                    float grain = MicroGrain(x, y) * 0.022f;
                    float lum = Mathf.Clamp01(vertGrad + diagBand + grain);
                    Color c = new Color(Mathf.Clamp01(lum * 0.975f), Mathf.Clamp01(lum * 0.992f), Mathf.Clamp01(lum * 1.01f), 1f);

                    float rimMask = Mathf.Clamp01(1f - Mathf.Max(0f, -dist - borderThickness));
                    float topRimBoost = Mathf.Lerp(0.86f, 1.0f, ny);
                    Color rimCol = new Color(topRimBoost, Mathf.Min(1f, topRimBoost + 0.04f), 1f, 1f);
                    c = Color.Lerp(c, rimCol, rimMask);
                    c.a *= outerAlpha;
                    pixels[y * w + x] = c;
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, w, h), new Vector2(0.5f, 0.5f), 100f, 0,
                SpriteMeshType.FullRect, new Vector4(slice, slice, slice, slice));
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakePlaymatWellSprite(string name, int w, int h, float radius, float borderThickness, int slice)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[w * h];
            Vector2 center = new Vector2((w - 1) * 0.5f, (h - 1) * 0.5f);
            Vector2 half = new Vector2(w * 0.5f - 1f, h * 0.5f - 1f);

            for (int y = 0; y < h; y++)
            {
                float ny = (y / (float)(h - 1)) * 2f - 1f;
                for (int x = 0; x < w; x++)
                {
                    float nx = (x / (float)(w - 1)) * 2f - 1f;
                    float dist = SdfRoundedBox(new Vector2(x, y) - center, half, radius);
                    float outerAlpha = Mathf.Clamp01(0.5f - dist);
                    if (outerAlpha <= 0f)
                    {
                        pixels[y * w + x] = Color.clear;
                        continue;
                    }

                    // Soft radial spotlight + delicate diagonal diamond weave texture
                    float radial = Mathf.Clamp01(1f - (nx * nx * 0.35f + ny * ny * 0.45f) * 0.42f);
                    float weave = (Mathf.Sin((x + y) * 0.42f) * Mathf.Sin((x - y) * 0.42f)) * 0.025f;
                    float grain = MicroGrain(x, y) * 0.018f;
                    float lum = Mathf.Clamp01(0.84f + radial * 0.14f + weave + grain);
                    Color c = new Color(lum * 0.90f, lum * 0.96f, lum, 1f);

                    float rimMask = Mathf.Clamp01(1f - Mathf.Max(0f, -dist - borderThickness));
                    c = Color.Lerp(c, new Color(0.86f, 0.96f, 1f, 1f), rimMask * 0.85f);
                    c.a *= outerAlpha;
                    pixels[y * w + x] = c;
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, w, h), new Vector2(0.5f, 0.5f), 100f, 0,
                SpriteMeshType.FullRect, new Vector4(slice, slice, slice, slice));
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakeTactileCapsuleSprite(string name, int w, int h, float radius, int slice)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[w * h];
            Vector2 center = new Vector2((w - 1) * 0.5f, (h - 1) * 0.5f);
            Vector2 half = new Vector2(w * 0.5f - 1f, h * 0.5f - 1f);

            for (int y = 0; y < h; y++)
            {
                float ny = y / (float)(h - 1);
                for (int x = 0; x < w; x++)
                {
                    float dist = SdfRoundedBox(new Vector2(x, y) - center, half, radius);
                    float outerAlpha = Mathf.Clamp01(0.5f - dist);
                    if (outerAlpha <= 0f)
                    {
                        pixels[y * w + x] = Color.clear;
                        continue;
                    }

                    // Sculpted acrylic capsule shading: bright top glass dome + soft sculpted bottom bevel + micro frost
                    float baseGrad = Mathf.Lerp(0.84f, 1.00f, Mathf.SmoothStep(0f, 1f, ny));
                    float gloss = Mathf.SmoothStep(0.50f, 0.94f, ny) * 0.12f;
                    float topSpec = Mathf.Exp(-Mathf.Pow(Mathf.Max(0f, -dist - 1.5f), 2f) * 0.35f) * Mathf.Clamp01((ny - 0.55f) * 2.4f) * 0.16f;
                    float bottomShade = Mathf.Clamp01((0.22f - ny) * 4.5f) * 0.08f;
                    float grain = MicroGrain(x, y) * 0.024f;
                    float lum = Mathf.Clamp01(baseGrad + gloss + topSpec - bottomShade + grain);

                    pixels[y * w + x] = new Color(lum, lum, Mathf.Min(1f, lum + 0.01f), outerAlpha);
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, w, h), new Vector2(0.5f, 0.5f), 100f, 0,
                SpriteMeshType.FullRect, new Vector4(slice, slice, slice, slice));
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakeTactileRimSprite(string name, int w, int h, float radius, float thickness, int slice)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[w * h];
            Vector2 center = new Vector2((w - 1) * 0.5f, (h - 1) * 0.5f);
            Vector2 half = new Vector2(w * 0.5f - 1f, h * 0.5f - 1f);

            for (int y = 0; y < h; y++)
            {
                float ny = y / (float)(h - 1);
                for (int x = 0; x < w; x++)
                {
                    float dist = SdfRoundedBox(new Vector2(x, y) - center, half, radius);
                    float outerAlpha = Mathf.Clamp01(0.5f - dist);
                    float innerAlpha = Mathf.Clamp01(dist + thickness + 0.5f);
                    float ring = outerAlpha * innerAlpha;
                    if (ring <= 0.001f)
                    {
                        pixels[y * w + x] = Color.clear;
                        continue;
                    }
                    float topLight = Mathf.Lerp(0.72f, 1.0f, ny);
                    pixels[y * w + x] = new Color(1f, 1f, 1f, ring * topLight);
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, w, h), new Vector2(0.5f, 0.5f), 100f, 0,
                SpriteMeshType.FullRect, new Vector4(slice, slice, slice, slice));
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakeTactileMedallionSprite(string name, int size)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[size * size];
            Vector2 center = new Vector2((size - 1) * 0.5f, (size - 1) * 0.5f);
            float r = size * 0.47f;

            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    Vector2 p = new Vector2(x, y) - center;
                    float d = p.magnitude - r;
                    float alpha = Mathf.Clamp01(0.6f - d);
                    if (alpha <= 0f)
                    {
                        pixels[y * size + x] = Color.clear;
                        continue;
                    }

                    Vector2 n = p / r;
                    float dome = Mathf.Clamp01(1f - (n.x * n.x + (n.y - 0.35f) * (n.y - 0.35f)) * 0.52f);
                    float crescentGloss = Mathf.Clamp01(1f - Mathf.Sqrt(n.x * n.x * 1.1f + Mathf.Pow((n.y - 0.42f) * 1.65f, 2f))) * 0.24f;
                    float innerRing = Mathf.Exp(-Mathf.Pow((-d - 4.2f), 2f) * 0.6f) * 0.14f;
                    float grain = MicroGrain(x, y) * 0.022f;
                    float lum = Mathf.Clamp01(0.76f + dome * 0.22f + crescentGloss + innerRing + grain);

                    pixels[y * size + x] = new Color(lum, lum, Mathf.Min(1f, lum + 0.015f), alpha);
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), 100f);
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakeCircleRimSprite(string name, int size, float thickness)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[size * size];
            Vector2 center = new Vector2((size - 1) * 0.5f, (size - 1) * 0.5f);
            float r = size * 0.47f;

            for (int y = 0; y < size; y++)
            {
                float ny = y / (float)(size - 1);
                for (int x = 0; x < size; x++)
                {
                    float d = (new Vector2(x, y) - center).magnitude - r;
                    float outer = Mathf.Clamp01(0.6f - d);
                    float inner = Mathf.Clamp01(d + thickness + 0.6f);
                    float ring = outer * inner;
                    if (ring <= 0.001f)
                    {
                        pixels[y * size + x] = Color.clear;
                        continue;
                    }
                    float topLight = Mathf.Lerp(0.70f, 1.0f, ny);
                    pixels[y * size + x] = new Color(1f, 1f, 1f, ring * topLight);
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), 100f);
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        static float SdfRoundedBox(Vector2 p, Vector2 halfSize, float radius)
        {
            Vector2 q = new Vector2(Mathf.Abs(p.x), Mathf.Abs(p.y)) - (halfSize - new Vector2(radius, radius));
            return Vector2.Max(q, Vector2.zero).magnitude + Mathf.Min(Mathf.Max(q.x, q.y), 0f) - radius;
        }

        Sprite MakeRoundedSprite(string name, int w, int h, float radius, float borderThickness, Color fill, Color stroke, int slice)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[w * h];
            Vector2 center = new Vector2((w - 1) * 0.5f, (h - 1) * 0.5f);
            Vector2 half = new Vector2(w * 0.5f - 1f, h * 0.5f - 1f);

            for (int y = 0; y < h; y++)
            {
                for (int x = 0; x < w; x++)
                {
                    float dist = SdfRoundedBox(new Vector2(x, y) - center, half, radius);
                    float outerAlpha = Mathf.Clamp01(0.5f - dist);
                    if (outerAlpha <= 0f)
                    {
                        pixels[y * w + x] = Color.clear;
                        continue;
                    }

                    Color c = fill;
                    if (borderThickness > 0.01f)
                    {
                        float rimMask = Mathf.Clamp01(1f - Mathf.Max(0f, -dist - borderThickness));
                        c = Color.Lerp(fill, stroke, rimMask);
                    }
                    c.a *= outerAlpha;
                    pixels[y * w + x] = c;
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, w, h), new Vector2(0.5f, 0.5f), 100f, 0,
                SpriteMeshType.FullRect, new Vector4(slice, slice, slice, slice));
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakeShadowSprite(string name, int w, int h, float radius, float blurWidth, int slice)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[w * h];
            Vector2 center = new Vector2((w - 1) * 0.5f, (h - 1) * 0.5f);
            Vector2 half = new Vector2(w * 0.5f - blurWidth, h * 0.5f - blurWidth);

            for (int y = 0; y < h; y++)
            {
                for (int x = 0; x < w; x++)
                {
                    float dist = SdfRoundedBox(new Vector2(x, y) - center, half, Mathf.Max(2f, radius - blurWidth * 0.4f));
                    float t = Mathf.Clamp01(1f - Mathf.Max(0f, dist) / blurWidth);
                    float alpha = t * t * (3f - 2f * t);
                    pixels[y * w + x] = new Color(1f, 1f, 1f, alpha);
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, w, h), new Vector2(0.5f, 0.5f), 100f, 0,
                SpriteMeshType.FullRect, new Vector4(slice, slice, slice, slice));
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakeAuraSprite(string name, int w, int h, float radius, int slice)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[w * h];
            Vector2 center = new Vector2((w - 1) * 0.5f, (h - 1) * 0.5f);
            float pad = 22f;
            Vector2 half = new Vector2(w * 0.5f - pad, h * 0.5f - pad);

            for (int y = 0; y < h; y++)
            {
                for (int x = 0; x < w; x++)
                {
                    float dist = SdfRoundedBox(new Vector2(x, y) - center, half, radius);
                    float outerGlow = dist >= 0f
                        ? Mathf.Exp(-dist * 0.145f) * Mathf.Clamp01(1f - dist / pad) * 1.05f
                        : Mathf.Clamp01(1f - (-dist) / 5.5f) * 0.90f;
                    float crispRing = Mathf.Exp(-Mathf.Abs(dist) * 0.65f) * 0.78f;
                    float a = Mathf.Clamp01(outerGlow + crispRing);
                    pixels[y * w + x] = new Color(1f, 1f, 1f, a);
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, w, h), new Vector2(0.5f, 0.5f), 100f, 0,
                SpriteMeshType.FullRect, new Vector4(slice, slice, slice, slice));
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakeGlowOrbSprite(string name, int size)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[size * size];
            Vector2 center = new Vector2((size - 1) * 0.5f, (size - 1) * 0.5f);
            float maxR = size * 0.48f;

            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float r = (new Vector2(x, y) - center).magnitude / maxR;
                    if (r >= 1f)
                    {
                        pixels[y * size + x] = Color.clear;
                        continue;
                    }
                    float core = Mathf.Exp(-r * r * 14f);
                    float halo = Mathf.Pow(1f - r, 2.2f) * 0.85f;
                    float a = Mathf.Clamp01(core + halo);
                    float whiteHot = Mathf.Clamp01(0.72f + core * 0.55f);
                    pixels[y * size + x] = new Color(whiteHot, whiteHot, 1f, a);
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), 100f);
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakeCrystalPipSprite(string name, int size)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[size * size];
            Vector2 center = new Vector2((size - 1) * 0.5f, (size - 1) * 0.5f);
            float r = size * 0.40f;

            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    Vector2 p = new Vector2(x, y) - center;
                    // Octagonal diamond crystal SDF
                    float d = Mathf.Max(
                        (Mathf.Abs(p.x) + Mathf.Abs(p.y)) * 0.73f,
                        Mathf.Max(Mathf.Abs(p.x), Mathf.Abs(p.y)) * 0.92f) - r;
                    float alpha = Mathf.Clamp01(0.6f - d);
                    if (alpha <= 0f)
                    {
                        pixels[y * size + x] = Color.clear;
                        continue;
                    }
                    // Specular upper-left facet + bright rim
                    float rim = Mathf.Clamp01(1f - Mathf.Max(0f, -d - 1.5f));
                    float facet = Mathf.Clamp01((-p.x + p.y) / (r * 1.4f)) * 0.35f;
                    float lum = Mathf.Clamp01(0.76f + facet + rim * 0.25f);
                    pixels[y * size + x] = new Color(lum, Mathf.Min(1f, lum + 0.06f), 1f, alpha);
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), 100f);
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        Sprite MakeLogoTriangleSprite(string name, int size)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear
            };
            var pixels = new Color[size * size];
            Vector2 a = new Vector2(size * 0.20f, size * 0.16f);
            Vector2 b = new Vector2(size * 0.20f, size * 0.84f);
            Vector2 c = new Vector2(size * 0.84f, size * 0.50f);

            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    Vector2 p = new Vector2(x, y);
                    float dist = SdfTriangle(p, a, b, c) - 2.2f;
                    float alpha = Mathf.Clamp01(0.6f - dist);
                    if (alpha <= 0f)
                    {
                        pixels[y * size + x] = Color.clear;
                        continue;
                    }
                    float grad = Mathf.Clamp01((y / (float)size) * 0.35f + 0.65f);
                    Color col = Color.Lerp(SkyDeep, SkyBright, grad);
                    col.a = alpha;
                    pixels[y * size + x] = col;
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(false, false);
            ownedObjects.Add(tex);

            var sp = Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), 100f);
            sp.name = name;
            ownedObjects.Add(sp);
            return sp;
        }

        static float SdfTriangle(Vector2 p, Vector2 p0, Vector2 p1, Vector2 p2)
        {
            Vector2 e0 = p1 - p0, e1 = p2 - p1, e2 = p0 - p2;
            Vector2 v0 = p - p0, v1 = p - p1, v2 = p - p2;
            Vector2 pq0 = v0 - e0 * Mathf.Clamp01(Vector2.Dot(v0, e0) / Vector2.Dot(e0, e0));
            Vector2 pq1 = v1 - e1 * Mathf.Clamp01(Vector2.Dot(v1, e1) / Vector2.Dot(e1, e1));
            Vector2 pq2 = v2 - e2 * Mathf.Clamp01(Vector2.Dot(v2, e2) / Vector2.Dot(e2, e2));
            float s = Mathf.Sign(e0.x * e2.y - e0.y * e2.x);
            Vector2 d = Vector2.Min(Vector2.Min(
                new Vector2(Vector2.Dot(pq0, pq0), s * (v0.x * e0.y - v0.y * e0.x)),
                new Vector2(Vector2.Dot(pq1, pq1), s * (v1.x * e1.y - v1.y * e1.x))),
                new Vector2(Vector2.Dot(pq2, pq2), s * (v2.x * e2.y - v2.y * e2.x)));
            return -Mathf.Sqrt(d.x) * Mathf.Sign(d.y);
        }

        public Sprite ToSprite(Texture2D tex)
        {
            if (tex == null) return null;
            Sprite sp;
            if (!spriteCache.TryGetValue(tex, out sp))
            {
                sp = Sprite.Create(tex, new Rect(0, 0, tex.width, tex.height), new Vector2(0.5f, 0.5f), 100f);
                sp.name = tex.name + "_Sprite";
                ownedObjects.Add(sp);
                spriteCache[tex] = sp;
            }
            return sp;
        }

        public static RectTransform CreateRect(string name, Transform parent)
        {
            var go = new GameObject(name, typeof(RectTransform));
            var rt = go.GetComponent<RectTransform>();
            rt.SetParent(parent, false);
            rt.localScale = Vector3.one;
            return rt;
        }

        /// <summary>
        /// Positions a RectTransform in top-left 1600x900 reference coordinates (matching desktop table layout math cleanly).
        /// </summary>
        public static void PlaceTopLeft(RectTransform rt, float x, float y, float w, float h)
        {
            rt.anchorMin = new Vector2(0f, 1f);
            rt.anchorMax = new Vector2(0f, 1f);
            rt.pivot = new Vector2(0f, 1f);
            rt.anchoredPosition = new Vector2(x, -y);
            rt.sizeDelta = new Vector2(w, h);
        }

        public static void Stretch(RectTransform rt, float padLeft = 0f, float padBottom = 0f, float padRight = 0f, float padTop = 0f)
        {
            rt.anchorMin = Vector2.zero;
            rt.anchorMax = Vector2.one;
            rt.pivot = new Vector2(0.5f, 0.5f);
            rt.offsetMin = new Vector2(padLeft, padBottom);
            rt.offsetMax = new Vector2(-padRight, -padTop);
        }

        public Image CreateImage(string name, Transform parent, Sprite sprite, Color color, bool sliced = true, bool raycast = false, Material mat = null)
        {
            var rt = CreateRect(name, parent);
            var img = rt.gameObject.AddComponent<Image>();
            img.sprite = sprite;
            img.color = color;
            img.type = (sliced && sprite != null && sprite.border != Vector4.zero) ? Image.Type.Sliced : Image.Type.Simple;
            img.raycastTarget = raycast;
            if (mat != null) img.material = mat;
            return img;
        }

        public RectTransform CreateFrostedPanel(string name, Transform parent, Color tint, bool modal = false, bool raycast = true)
        {
            var root = CreateRect(name, parent);

            // Soft cerulean elevation drop-shadow behind the frosted panel (ignoreLayout so LayoutGroups never displace it!)
            var shadow = CreateImage("Shadow", root, PanelShadow, GlassShadowColor, true, false);
            Stretch(shadow.rectTransform, -10f, -13f, -10f, -7f);
            shadow.gameObject.AddComponent<LayoutElement>().ignoreLayout = true;

            // Frosted blur panel body
            var body = CreateImage("GlassSurface", root, PanelGlass, tint, true, raycast,
                modal ? FrostedModalMaterial : FrostedMaterial);
            Stretch(body.rectTransform);
            body.gameObject.AddComponent<LayoutElement>().ignoreLayout = true;

            return root;
        }

        public TextMeshProUGUI CreateText(string name, Transform parent, string content, float fontSize, Color color,
            FontStyles style = FontStyles.Normal, TextAlignmentOptions align = TextAlignmentOptions.MidlineLeft,
            bool wrap = true)
        {
            var rt = CreateRect(name, parent);
            var tmp = rt.gameObject.AddComponent<TextMeshProUGUI>();
            if (PrimaryFont != null) tmp.font = PrimaryFont;
            tmp.text = content ?? "";
            tmp.fontSize = fontSize;
            tmp.color = color;
            tmp.fontStyle = style;
            tmp.alignment = align;
            tmp.textWrappingMode = wrap ? TextWrappingModes.Normal : TextWrappingModes.NoWrap;
            tmp.overflowMode = wrap ? TextOverflowModes.Ellipsis : TextOverflowModes.Ellipsis;
            tmp.raycastTarget = false;
            tmp.richText = true;
            return tmp;
        }

        public void Dispose()
        {
            foreach (var obj in ownedObjects)
            {
                if (obj != null) UnityEngine.Object.Destroy(obj);
            }
            ownedObjects.Clear();
            spriteCache.Clear();
        }
    }
}
