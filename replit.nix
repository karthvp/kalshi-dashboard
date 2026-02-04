{ pkgs }: {
  deps = [
    pkgs.nodejs_20
    pkgs.python311
    pkgs.python311Packages.pip
    pkgs.python311Packages.flask
    pkgs.python311Packages.flask-cors
    pkgs.python311Packages.requests
    pkgs.python311Packages.cryptography
    pkgs.python311Packages.numpy
    pkgs.python311Packages.gunicorn
    pkgs.python311Packages.psycopg2
  ];
}
