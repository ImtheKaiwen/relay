; Relay NSIS hooks (referenced from tauri.conf.json -> bundle.windows.nsis.installerHooks).
;
; Tauri's uninstaller removes a Start Menu shortcut only when it points at *this* install
; directory. If the app was installed to a different directory earlier (custom /D=, moved
; profile) the shared "Relay.lnk" then outlives the uninstall (seen in WP-02 testing).
; After a real uninstall (not an update), once no install is registered any more, remove it.
!macro NSIS_HOOK_POSTUNINSTALL
  ${If} $UpdateMode <> 1
    ReadRegStr $0 HKCU "${UNINSTKEY}" "UninstallString"
    ${If} $0 == ""
      Delete "$SMPROGRAMS\${PRODUCTNAME}.lnk"
    ${EndIf}
  ${EndIf}
!macroend
