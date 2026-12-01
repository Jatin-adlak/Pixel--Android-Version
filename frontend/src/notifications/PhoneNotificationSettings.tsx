import Feather from "@expo/vector-icons/Feather";
import { useEffect, useState } from "react";
import { Pressable, StyleSheet, Switch, Text, View } from "react-native";
import { api } from "../auth/api";
import { palette } from "../pixel/data";
import type { PhoneNotifications } from "./types";

const categories = {
  campus: "Campus announcements and uploads",
  social: "Follows and comments",
  face_search: "Photo search results",
  reminders: "Event reminders",
};
type Category = keyof typeof categories;
type Preferences = Record<Category, boolean>;
const path = "/notifications/preferences/";

export default function PhoneNotificationSettings({ dark, phone }: { dark: boolean; phone: PhoneNotifications }) {
  const theme = dark ? palette.dark : palette.light;
  const [preferences, setPreferences] = useState<Preferences | null>(null);
  const [updating, setUpdating] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void api<Preferences>(path, { signal: controller.signal })
      .then((result) => {
        if (!controller.signal.aborted) setPreferences(result);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Couldn’t load your notification preferences.");
      });
    return () => controller.abort();
  }, [attempt]);

  const update = async (category: Category, value: boolean) => {
    setUpdating(true);
    setError("");
    try {
      setPreferences(await api<Preferences>(path, {
        method: "PATCH",
        body: JSON.stringify({ [category]: value }),
      }));
    } catch {
      setError("Couldn’t save your notification preference. Try again.");
    } finally {
      setUpdating(false);
    }
  };
  const action = {
    unavailable: "",
    checking: "",
    permission: "Enable on this phone",
    blocked: "Open Android settings",
    enabled: "Android notification settings",
    error: "Retry phone setup",
  }[phone.status];
  const accent = dark ? "#9AB9FF" : palette.blue;

  return (
    <View style={[styles.card, { backgroundColor: theme.surface }]}>
      <View style={styles.titleRow}>
        <Feather name="bell" size={20} color={accent} />
        <Text style={[styles.label, { color: theme.text }]}>Phone notifications</Text>
      </View>
      <Text style={[styles.note, { color: theme.muted }]}>
        {phone.status === "enabled"
          ? "Alerts are enabled on this phone. These categories apply to your account."
          : phone.status === "error"
            ? "PIXEL couldn’t set up alerts on this phone. Check your connection and try again."
            : "Allow alerts on this phone. Inbox updates are always available."}
      </Text>
      {Boolean(action) && (
        <Pressable accessibilityRole="button" onPress={phone.enable} style={styles.action}>
          <Text style={[styles.label, { color: accent }]}>{action}</Text>
        </Pressable>
      )}
      {preferences && Object.entries(categories).map(([key, label]) => {
        const category = key as Category;
        return (
          <View key={category} style={[styles.row, { borderTopColor: theme.line }]}>
            <Text style={[styles.category, { color: theme.text }]}>{label}</Text>
            <Switch
              accessibilityLabel={label}
              value={preferences[category]}
              disabled={updating}
              onValueChange={(value) => void update(category, value)}
              trackColor={{ true: palette.blue }}
            />
          </View>
        );
      })}
      {Boolean(error) && (
        <Text accessibilityLiveRegion="polite" style={[styles.note, { color: theme.text }]}>{error}</Text>
      )}
      {!preferences && Boolean(error) && (
        <Pressable accessibilityRole="button" style={styles.action} onPress={() => {
          setError("");
          setAttempt((current) => current + 1);
        }}>
          <Text style={[styles.label, { color: accent }]}>Try again</Text>
        </Pressable>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderRadius: 20, padding: 18, gap: 8 },
  titleRow: { flexDirection: "row", alignItems: "center", gap: 12 },
  label: { fontSize: 14, fontWeight: "600" },
  note: { fontSize: 12, lineHeight: 18 },
  action: { minHeight: 44, justifyContent: "center", alignSelf: "flex-start" },
  row: { minHeight: 48, borderTopWidth: 1, flexDirection: "row", alignItems: "center", gap: 8 },
  category: { flex: 1, fontSize: 13 },
});
