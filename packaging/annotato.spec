# Private, platform-independent Python modules: ship source, not versioned .pyc.
%global __brp_python_bytecompile %{nil}

Name:           annotato
Version:        %{annotato_version}
Release:        1
Summary:        Clipboard-first screenshot annotation and image markup editor
License:        MIT AND ISC
URL:            https://github.com/trentboeschen/annotato
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3
BuildRequires:  python3-cairo
BuildRequires:  python3-cairosvg
BuildRequires:  python3-pillow
BuildRequires:  desktop-file-utils
BuildRequires:  tar
BuildRequires:  gzip
Requires:       python3
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk4 >= 4.10
Requires:       libadwaita >= 1.4
Requires:       gdk-pixbuf2
Requires:       glycin-loaders
Requires:       pango
Requires:       librsvg2
Requires:       hicolor-icon-theme
Requires:       desktop-file-utils
Requires:       wl-clipboard
Requires:       xclip

%description
Native GTK editor for drawing, highlighting, text, vector shapes, cropping,
redaction and clipboard export. Opens supported image files from the desktop
or automatically loads the clipboard image.

%prep
%setup -q

%build
/usr/bin/python3 tools/generate_shapes.py

%install
install -d %{buildroot}%{_bindir} \
    %{buildroot}%{_datadir}/annotato \
    %{buildroot}%{_datadir}/applications \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps
install -pm 0755 packaging/launcher %{buildroot}%{_bindir}/annotato
install -pm 0644 app/*.py %{buildroot}%{_datadir}/annotato/
cp -R app/icons %{buildroot}%{_datadir}/annotato/
install -pm 0644 packaging/*.desktop %{buildroot}%{_datadir}/applications/
install -pm 0644 packaging/*.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/
install -d %{buildroot}%{_docdir}/annotato/shapes-source
install -pm 0644 README.md %{buildroot}%{_docdir}/annotato/README.md
install -pm 0644 shapes-source/README.md %{buildroot}%{_docdir}/annotato/shapes-source/README.md

%check
/usr/bin/python3 -m unittest discover -s tests -v
desktop-file-validate packaging/*.desktop

%files
%license LICENSE LUCIDE-LICENSE
%doc %{_docdir}/annotato/
%{_bindir}/annotato
%{_datadir}/annotato/
%{_datadir}/applications/org.annotato.Editor.desktop
%{_datadir}/icons/hicolor/scalable/apps/org.annotato.Editor.svg
