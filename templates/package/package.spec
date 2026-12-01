
#
# spec file for package PACKAGE
#

Name:           PACKAGE
Version:        VERSION
Release:        0
Summary:        DESCRIPTION
License:        SPDX-LICENSE
URL:            https://github.com/OWNER/REPOSITORY
Source0:        %{name}-%{version}.tar.gz

BuildRequires:  cmake
BuildRequires:  gcc-c++
BuildRequires:  ninja

%description
DESCRIPTION

%prep
%setup -q -c -T
tar -xf %{SOURCE0} --strip-components=1

%build
cmake -S . -B build -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=%{_prefix} \
    -DCMAKE_INSTALL_LIBDIR=%{_libdir} \
    -DCMAKE_CXX_FLAGS="%{optflags}"

cmake --build build --parallel %{?_smp_build_ncpus}

%install
DESTDIR=%{buildroot} cmake --install build

%files
%license LICENSE
%doc README.md
# Add actual installed files here.

%changelog
