#
# spec file for package adw-gtk3
#

Name:           adw-gtk3
Version:        6.5
Release:        0
Summary:        Unofficial GTK3 port of libadwaita
License:        LGPL-2.1-only
URL:            https://github.com/lassekongo83/adw-gtk3
Source0:        https://github.com/lassekongo83/adw-gtk3/archive/34a69db97369475e931b10ce699d0be2307a5def.tar.gz#/%{name}-%{version}.tar.gz

BuildRequires:  meson >= 1.3.2
BuildRequires:  ninja
BuildRequires:  sassc

%description
adw-gtk3 is an unofficial GTK3 port of libadwaita, the GTK4 widget library used by
GNOME applications. It brings the Adwaita look and feel to GTK3 applications,
including light and dark variants.

%prep
%setup -q -c -T
tar -xf %{SOURCE0} --strip-components=1
# The sassc package provides the 'sassc' binary, not 'sass',
# and does not support the '--no-source-map' option.
sed -i "s/find_program('sass')/find_program('sass', 'sassc')/" src/meson.build
sed -i "s/, '--no-source-map'//" src/meson.build

%build
meson setup builddir \
    --buildtype=release \
    --prefix=%{_prefix}
ninja -C builddir -j%{?_smp_build_ncpus}

%install
DESTDIR=%{buildroot} ninja -C builddir install

%check
test -d %{buildroot}%{_datadir}/themes/adw-gtk3
test -d %{buildroot}%{_datadir}/themes/adw-gtk3-dark

%files
%license LICENSE
%doc README.md
%{_datadir}/themes/adw-gtk3/
%{_datadir}/themes/adw-gtk3-dark/

%changelog
