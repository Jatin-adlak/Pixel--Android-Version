import type { PhoneNotificationOptions, PhoneNotifications } from "./types";

export default function usePhoneNotifications(_options: PhoneNotificationOptions): PhoneNotifications {
  return { status: "unavailable", enable: () => {} };
}
