import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import { api } from "../auth/api";
import DesignedButton from "../pixel/DesignedButton";
import { palette } from "../pixel/data";
import type { CampusEvent } from "./types";

export default function SpotlightReminder({ event, dark }: {
  event: CampusEvent;
  dark: boolean;
}) {
  const path = `/spotlights/${event.id}/reminder/`;
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    void api<{ enabled: boolean; eligible: boolean }>(path, { signal: controller.signal })
      .then((status) => {
        if (!controller.signal.aborted && status.eligible) setEnabled(status.enabled);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Couldn’t load the event reminder.");
      });
    return () => controller.abort();
  }, [path]);
  const toggle = async () => {
    setBusy(true);
    setError("");
    try {
      await api(path, { method: enabled ? "DELETE" : "PUT" });
      setEnabled(!enabled);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn’t update the reminder.");
    } finally {
      setBusy(false);
    }
  };
  if (enabled === null && !error) return null;
  const label = enabled ? "Cancel reminder" : "Remind me · 24 hours before";
  return (
    <View style={{ alignItems: "flex-start", gap: 8, marginBottom: 12 }}>
      {enabled !== null && (
        <DesignedButton compact label={label} disabled={busy} onPress={() => void toggle()}>
          {label}
        </DesignedButton>
      )}
      {!!error && <Text accessibilityRole="alert" style={{ color: (dark ? palette.dark : palette.light).text }}>{error}</Text>}
    </View>
  );
}
