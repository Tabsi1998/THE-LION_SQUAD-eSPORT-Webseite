import { useEffect, useRef, useState } from "react";
import { SelectField, TextField } from "@/components/tls/FormFields";
import { OTHER_PLATFORM, PLATFORM_MAX_LENGTH, PLATFORM_OPTIONS, listPlatform } from "@/lib/platforms";

// Plattform eines Turniers (#1282): Auswahl aus der Liste wie im Profil, Freitext nur unter „Andere“. Ein gespeicherter Name
// aus der Liste wählt seinen Eintrag; was nicht in der Liste steht, erscheint unter „Andere“ mit dem alten Text. Steht der
// getippte Text doch in der Liste („ps5“), wird er beim Verlassen des Felds zum Eintrag.
export function PlatformField({ value, onChange, testId = "platform", className = "" }) {
  const listed = listPlatform(value);
  const [other, setOther] = useState(() => Boolean(String(value || "").trim()) && !listed);
  const typing = useRef(false);

  // Ein neuer Wert von außen (Turnier geladen, Formular zurückgesetzt) bestimmt die Auswahl - nicht während des Tippens.
  useEffect(() => {
    if (typing.current) return;
    if (listed) setOther(false);
    else if (String(value || "").trim()) setOther(true);
  }, [value, listed]);

  const choose = (next) => {
    if (next === OTHER_PLATFORM) {
      setOther(true);
      // Ein Listeneintrag ist kein Freitext - „Andere“ beginnt leer, ein alter Freitext bleibt stehen.
      onChange(listed ? "" : value || "");
      return;
    }
    setOther(false);
    onChange(next);
  };

  const leaveText = () => {
    typing.current = false;
    if (listed) {
      setOther(false);
      onChange(listed);
    }
  };

  return (
    <div className={`min-w-0 space-y-3 ${className}`} data-testid={`${testId}-field`}>
      <SelectField
        label="Plattform"
        value={other ? OTHER_PLATFORM : listed || ""}
        onChange={choose}
        options={PLATFORM_OPTIONS}
        testId={testId}
      />
      {other && (
        <div onFocus={() => { typing.current = true; }} onBlur={leaveText}>
          <TextField
            label="Andere Plattform"
            value={value || ""}
            onChange={onChange}
            maxLength={PLATFORM_MAX_LENGTH}
            placeholder="z.B. Arcade-Automat"
            hint="Nur, wenn die Plattform nicht in der Liste steht. Leer gelassen, steht beim Turnier keine Plattform."
            testId={`${testId}-other`}
          />
        </div>
      )}
    </div>
  );
}
