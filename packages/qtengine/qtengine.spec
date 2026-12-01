
#
# spec file for package qtengine
#

Name:           qtengine
Version:        0.2.4
Release:        0
Summary:        Configurable Qt5 and Qt6 platform theme
License:        BSD-2-Clause
URL:            https://github.com/kossLAN/qtengine
Source0:        https://github.com/kossLAN/qtengine/archive/df169d5cd3fa66f8239b76f6c8de811b1f831940.tar.gz#/%{name}-%{version}.tar.gz

BuildRequires:  cmake >= 3.16
BuildRequires:  gcc-c++
BuildRequires:  ninja
BuildRequires:  extra-cmake-modules >= 5.102.0

# Qt5 dependencies
BuildRequires:  libqt5-qtbase-devel
BuildRequires:  libqt5-qtbase-private-headers-devel
BuildRequires:  libQt5PlatformSupport-devel-static
BuildRequires:  cmake(Qt5QuickControls2)
BuildRequires:  cmake(KF5Config) >= 5.102.0
BuildRequires:  cmake(KF5ConfigWidgets) >= 5.102.0
BuildRequires:  cmake(KF5IconThemes) >= 5.102.0

# Qt6 dependencies
BuildRequires:  cmake(Qt6Core) >= 6.9
BuildRequires:  cmake(Qt6Gui)
BuildRequires:  cmake(Qt6Widgets)
BuildRequires:  cmake(Qt6DBus)
BuildRequires:  cmake(Qt6GuiPrivate)
BuildRequires:  cmake(Qt6CorePrivate)
BuildRequires:  cmake(Qt6QuickControls2)
BuildRequires:  cmake(KF6Config) >= 6.20.0
BuildRequires:  cmake(KF6ColorScheme) >= 6.20.0
BuildRequires:  cmake(KF6IconThemes) >= 6.20.0

%description
QtEngine is a configurable Qt5 and Qt6 platform theme
using the KDE color scheme format.

It provides shared configuration for colors, icons,
fonts, widget styles and miscellaneous appearance
settings across Qt5 and Qt6 applications.

%prep
%setup -q -c -T
tar -xf %{SOURCE0} --strip-components=1

%build
cmake -S . -B build -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=%{_prefix} \
    -DCMAKE_INSTALL_LIBDIR=%{_libdir} \
    -DCMAKE_CXX_FLAGS="%{optflags}" \
    -DCMAKE_SKIP_INSTALL_RPATH=ON \
    -DBUILD_QT5=ON \
    -DBUILD_QT6=ON \
    -DQT5_PLUGINDIR=%{_libdir}/qt5/plugins \
    -DQT6_PLUGINDIR=%{_libdir}/qt6/plugins \
    -DQT5_LIBDIR=%{_libdir}

cmake --build build --parallel %{?_smp_build_ncpus}

%install
DESTDIR=%{buildroot} cmake --install build

%check
test -f %{buildroot}%{_libdir}/libqt5engine-common.so
test -f %{buildroot}%{_libdir}/libqt6engine-common.so
test -f %{buildroot}%{_libdir}/qt5/plugins/platformthemes/libqt5engine-plugin.so
test -f %{buildroot}%{_libdir}/qt6/plugins/platformthemes/libqt6engine-plugin.so
test -f %{buildroot}%{_libdir}/qt5/plugins/styles/libqt5engine-style.so
test -f %{buildroot}%{_libdir}/qt6/plugins/styles/libqt6engine-style.so

%files
%license LICENSE
%doc README.md
%{_libdir}/libqt5engine-common.so
%{_libdir}/libqt6engine-common.so
%{_libdir}/qt5/plugins/platformthemes/libqt5engine-plugin.so
%{_libdir}/qt6/plugins/platformthemes/libqt6engine-plugin.so
%{_libdir}/qt5/plugins/styles/libqt5engine-style.so
%{_libdir}/qt6/plugins/styles/libqt6engine-style.so
%dir %{_libdir}/qt5/plugins/platformthemes
%dir %{_libdir}/qt5/plugins/styles
%dir %{_libdir}/qt6/plugins/styles

%changelog
