Name:           feDAX3
Version:        1.2.0
Release:        1%{?dist}
Summary:        Dolby Atmos DAX3 DSP pipeline and GTK4 GUI for PipeWire

License:        MIT
URL:            https://github.com/kartik-commits/feDAX3
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch
BuildRequires:  systemd-rpm-macros

Requires:       python3
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita
Requires:       pipewire
Requires:       pulseaudio-utils
Requires:       ladspa-swh-plugins

%description
Dolby Atmos DAX3 DSP pipeline and native GTK4/Libadwaita GUI for Fedora PipeWire,
featuring 4 profiles, 20-band Graphic EQ, Intelligent EQ, Bass/Dialogue Enhancers,
Acoustic Crossfeed Virtualizer, SC4 Volume Leveler, and Lookahead Limiter.

%prep
%autosetup

%install
install -Dm755 dolby-atmos-gui %{buildroot}%{_bindir}/dolby-atmos-gui
install -Dm755 dolby-profile %{buildroot}%{_bindir}/dolby-profile
install -Dm755 dolby-router %{buildroot}%{_bindir}/dolby-router
install -d %{buildroot}%{_datadir}/fedax3/fedax3
install -m644 fedax3/*.py %{buildroot}%{_datadir}/fedax3/fedax3/
install -Dm644 assets/fedax3.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/fedax3.svg
install -Dm644 /dev/stdin %{buildroot}%{_userunitdir}/fedax3-router.service <<'EOF'
[Unit]
Description=feDAX3 PipeWire USB DAC Hotplug & Reboot Router
After=pipewire.service wireplumber.service filter-chain.service
Wants=filter-chain.service

[Service]
ExecStart=/usr/bin/dolby-router
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
EOF
install -Dm644 /dev/stdin %{buildroot}%{_datadir}/applications/dolby-atmos-dax3.desktop <<'EOF'
[Desktop Entry]
Name=Dolby Atmos DAX3
Comment=Dolby Atmos DAX3 Equalizer & Spatializer for PipeWire
Exec=/usr/bin/dolby-atmos-gui
Icon=fedax3
StartupWMClass=com.dolby.dax3.fedora
Terminal=false
Type=Application
Categories=AudioVideo;Audio;Mixer;Settings;
Keywords=Dolby;Atmos;DAX3;Equalizer;PipeWire;Audio;
EOF

%post
%systemd_user_post fedax3-router.service

%preun
%systemd_user_preun fedax3-router.service

%files
%license LICENSE
%doc README.md
%{_bindir}/dolby-atmos-gui
%{_bindir}/dolby-profile
%{_bindir}/dolby-router
%{_userunitdir}/fedax3-router.service
%{_datadir}/fedax3/
%{_datadir}/icons/hicolor/scalable/apps/fedax3.svg
%{_datadir}/applications/dolby-atmos-dax3.desktop

%changelog
* Thu Dec 17 2026 Kartik Lashkare <lashkare@duck.com> - 1.2.0-1
- Persistent debounced --watch router, live GUI sink refresh, toggle/next CLI, per-device auto-profile, and Wayland StartupWMClass icon fix

* Tue Dec 15 2026 Kartik Lashkare <lashkare@duck.com> - 1.1.0-1
- Add USB DAC hotplug/reboot router, Output Device selector, JSON/XML import/export, and Reset Profile

* Fri Dec 11 2026 Kartik Lashkare <lashkare@duck.com> - 1.0.0-1
- Initial v1.0.0 Fedora RPM package
