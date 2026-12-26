import { settings } from "../../settings/store";
import { Button, Row, Select } from "../../ui/controls";
import { t } from "../../i18n";
import { noticeSounds } from "../../lib/sound";
import { noWinApis } from "../../platform/native";
import type { NoticeSoundSetting } from "./rules";
import { pickSoundFile, playNoticeSound, soundFileError } from "./store";

/** The sound of notices, breaks or water reminders: off, one of Crest's, or the user's own file, which is one for all three. */
export function SoundRows({ hint, sound: saved, set }: { hint: string; sound: NoticeSoundSetting; set: (sound: NoticeSoundSetting) => void }) {
  // The own file, in a backup from Windows, plays as Ding where its picker does not exist (notice_sound.rs).
  const sound = noWinApis && saved === "file" ? "ding" : saved;
  const file = settings.use().notices.soundFile;
  const fileError = soundFileError.use();
  return (
    <>
      <Row icon="music_note" label={t("Ton")} hint={hint}>
        <div className="flex items-center gap-2">
          {sound !== "off" && <Button onClick={() => playNoticeSound(sound)}>{t("Probehören")}</Button>}
          <Select<NoticeSoundSetting>
            width="w-36"
            value={sound}
            // The first time, "own file" opens the picker; cancelled, the sound stays as it was.
            onChange={(next) => {
              soundFileError.set(null);
              if (next === "file" && !file) void pickSoundFile(set);
              else set(next);
            }}
            options={[
              { value: "off", label: t("Aus") },
              ...noticeSounds.map((s) => ({ value: s.value, label: t(s.label) })),
              // The picker for it is Windows' (notice_sound.rs).
              ...(noWinApis ? [] : [{ value: "file" as const, label: t("Eigene Datei") }]),
            ]}
          />
        </div>
      </Row>
      {/* Also after a refused first pick, which leaves the sound as it was, so the reason shows. */}
      {(sound === "file" || fileError !== null) && (
        <Row icon="audio_file"
          label={t("Tondatei")}
          hint={
            fileError === "format" ? t("Diese Datei kann Crest nicht abspielen: MP3, WAV, OGG, M4A oder FLAC")
            : fileError === "size" ? t("Die Datei ist größer als 5 MB")
            : fileError ? t("Die Datei konnte nicht kopiert werden")
            : file || t("Keine Datei gewählt")
          }
        >
          <Button onClick={() => void pickSoundFile(set)}>{t("Datei wählen …")}</Button>
        </Row>
      )}
    </>
  );
}
