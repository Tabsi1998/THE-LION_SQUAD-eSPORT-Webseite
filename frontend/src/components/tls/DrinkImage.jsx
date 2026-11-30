import { useEffect, useState } from "react";
import { GlassWater } from "lucide-react";
import { LazyImg } from "@/components/tls/LazyImg";
import { widthsForDisplay } from "@/lib/imageVariants";
import "@/components/tls/tally.css";

// Bild eines Getränks an der Strichliste (#2634): am Terminal groß, am Handy, in der Verwaltung und in der Kasse klein. Das
// Bild liegt auf der Website (aus Dolibarr übernommen oder hochgeladen) - es kommt in der passenden Fassung, nie aus Dolibarr.
// Transparente PNGs stehen auf einer leicht helleren Mulde mit weichem Schatten, damit auch dunkle Flaschen auf dunklem Grund
// lesbar sind. Ohne Bild (oder wenn es nicht lädt) steht ein ruhiges Glas-Symbol in derselben Mulde - nie eine leere Fläche.
// Das Bild ist Schmuck: der Name steht immer daneben, darum `alt=""`.

export function DrinkImage({ src, size = 48, priority = false, className = "", testId }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [src]);
  const shown = Boolean(src) && !failed;
  const icon = Math.max(14, Math.round(size * 0.42));
  return (
    <span className={`tally-drink-img rounded-sm ${className}`.trim()} style={{ width: size, height: size }}
      data-testid={testId} data-image={shown ? "bild" : "platzhalter"} aria-hidden="true">
      {shown ? (
        <LazyImg src={src} alt="" sizes={`${size}px`} widths={widthsForDisplay(size)} width={size} height={size} priority={priority}
          className="tally-drink-img__pic" onError={() => setFailed(true)} draggable={false} />
      ) : (
        <GlassWater className="tally-drink-img__placeholder" style={{ width: icon, height: icon }} strokeWidth={1.75} />
      )}
    </span>
  );
}

export default DrinkImage;
