import Feather from "@expo/vector-icons/Feather";
import type { ComponentProps } from "react";
import { StyleSheet, Text, View } from "react-native";
import { palette } from "./data";

type Props = {
  dark: boolean;
  icon: ComponentProps<typeof Feather>["name"];
  label: string;
};

export default function InboxEmptyState({ dark, icon, label }: Props) {
  const theme = dark ? palette.dark : palette.light;
  return (
    <View style={[styles.card, { borderColor: theme.line, backgroundColor: theme.surface }]}>
      <View style={[styles.icon, { backgroundColor: theme.background }]}>
        <Feather name={icon} size={19} color={dark ? "#9AB9FF" : palette.blue} />
      </View>
      <Text style={[styles.label, { color: theme.text }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    alignItems: "center",
    borderRadius: 18,
    borderWidth: 1,
    gap: 10,
    paddingHorizontal: 16,
    paddingVertical: 24,
  },
  icon: {
    alignItems: "center",
    justifyContent: "center",
    width: 40,
    height: 40,
    borderRadius: 20,
  },
  label: {
    textAlign: "center",
    fontSize: 14,
    fontWeight: "700",
  },
});
