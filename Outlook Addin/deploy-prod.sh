#!/bin/bash

# Stop script execution on error
set -e

echo "Starting production deployment process..."

# 1. Build production version
echo "Building production version..."
npm run build

# 2. Ensure nginx configuration directory exists
sudo mkdir -p /etc/nginx/conf.d

# 3. Copy nginx configuration file
echo "Configuring nginx..."
sudo cp nginx.conf /etc/nginx/conf.d/digitalepoststelle.conf

# 4. Create and clean website directory
echo "Cleaning website directory..."
sudo rm -rf /usr/share/nginx/html/*

# 5. Copy build files to nginx service directory
echo "Deploying files..."
sudo cp -r dist/* /usr/share/nginx/html/

# 6. Set appropriate permissions
sudo chown -R $USER:$USER /usr/share/nginx/html

# 7. Create log directory and set permissions
echo "Configuring log directory permissions..."
sudo mkdir -p /var/log/nginx
sudo chown -R $USER:$USER /var/log/nginx
sudo chmod 777 /var/log/nginx

# 8. Set certificate directory permissions
echo "Configuring certificate directory permissions..."
# Set parent directory permissions
sudo chmod 777 /etc/letsencrypt
sudo chmod 777 /etc/letsencrypt/live
sudo chmod 777 /etc/letsencrypt/archive

# Set domain directory permissions
sudo chmod 777 /etc/letsencrypt/live/digitalepoststelle.jaeger-gruppe.de
sudo chmod 777 /etc/letsencrypt/archive/digitalepoststelle.jaeger-gruppe.de

# Set certificate file permissions
sudo chmod 777 /etc/letsencrypt/live/digitalepoststelle.jaeger-gruppe.de/fullchain.pem
sudo chmod 777 /etc/letsencrypt/live/digitalepoststelle.jaeger-gruppe.de/privkey.pem
sudo chmod 777 /etc/letsencrypt/archive/digitalepoststelle.jaeger-gruppe.de/fullchain*.pem
sudo chmod 777 /etc/letsencrypt/archive/digitalepoststelle.jaeger-gruppe.de/privkey*.pem

# Set ownership
sudo chown -R $USER:$USER /etc/letsencrypt/live/digitalepoststelle.jaeger-gruppe.de
sudo chown -R $USER:$USER /etc/letsencrypt/archive/digitalepoststelle.jaeger-gruppe.de

# 9. Check nginx configuration
echo "Checking nginx configuration..."
sudo nginx -t

# 10. Restart nginx service
echo "Restarting nginx service..."
sudo systemctl restart nginx

echo "Deployment completed!"
echo "Please visit https://digitalepoststelle.jaeger-gruppe.de to check deployment result"