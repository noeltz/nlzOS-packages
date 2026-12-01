#
# spec file for package adw-gtk3
#

Name:           adw-gtk3
Version:        6.5
Release:        0
Summary:        Unofficial GTK3 port of libadwaita
License:        LGPL-2.1-only
URL:            https://github.com/lassekongo83/adw-gtk3
Source0:        https://github.com/lassekongo83/adw-gtk3/releases/download/v6.5/adw-gtk3v6.5.tar.xz#/adw-gtk3-6.5.tar.xz
Source1:        https://raw.githubusercontent.com/lassekongo83/adw-gtk3/v6.5/LICENSE#/LICENSE

BuildArch:      noarch

%description
adw-gtk3 is an unofficial GTK3 port of libadwaita, the GTK4 widget library used by
GNOME applications. It brings the Adwaita look and feel to GTK3 applications,
including light and dark variants.

The upstream release tarball ships pre-compiled CSS, so no meson/sass build
is required.

%prep
%setup -c -n adw-gtk3v%{version}
cp %{SOURCE1} .

%build
# CSS is pre-compiled in the upstream release tarball; nothing to build.

%install
install -d %{buildroot}%{_datadir}/themes/
cp -a adw-gtk3 adw-gtk3-dark %{buildroot}%{_datadir}/themes/

%files
%license LICENSE
%dir %{_datadir}/themes/adw-gtk3
%{_datadir}/themes/adw-gtk3/
%dir %{_datadir}/themes/adw-gtk3-dark
%{_datadir}/themes/adw-gtk3-dark/

%changelog
