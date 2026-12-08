# PSD Photo Mockup Layers

Drop exported PNG layers from your t-shirt PSD mockup (e.g., from Photoshop or [Photopea](https://www.photopea.com/)) into this folder (`frontend/public/mockup/`).

Make sure every exported PNG has the **exact same dimensions** (recommended: `1200×1200` or `1500×1500`).

## Required Files (activates `PSD Photo Mockup` mode automatically)
1. **`shirt-mask.png`**
   - Solid white (`#FFFFFF`) silhouette of the t-shirt on a **transparent** background.
   - Used to tint the shirt to any hex color and clip the printed artwork cleanly to the garment edges.
2. **`shirt-shadows.png`**
   - The grayscale folds, collar ribbing, seams, and shadow shading layer (from the PSD's *Shadows* / *Multiply* layer) on a white background.
   - Composited with `multiply` **above** both the shirt color and your AI artwork.

## Optional Files (for extra realism)
3. **`background.png`**
   - Just the studio backdrop (with the shirt layers hidden). If omitted, Tee-Buddy uses a clean dark studio radial gradient.
4. **`displacement.png`**
   - A slightly blurred grayscale copy of the shirt folds (Gaussian Blur ~4–6px).
   - Enables the **Fabric Wrinkle Warp** toggle in the UI so printed graphics physically bend along the fabric creases.
