#!/usr/bin/env bash
# Deploy to AWS with the SAM CLI.  Prereqs: aws configure ; pip install aws-sam-cli
set -euo pipefail
cd "$(dirname "$0")"
REGION=${AWS_REGION:-ap-south-1}
STACK=${STACK:-greentech-climate}
PREFIX=${COGNITO_PREFIX:-greentech-climate-$RANDOM}

./build.sh
sam deploy --template-file template.yaml --stack-name "$STACK" --region "$REGION" \
  --capabilities CAPABILITY_IAM --resolve-s3 --no-confirm-changeset \
  --parameter-overrides "OpenWeatherApiKey=${OPENWEATHER_API_KEY:-}" "CognitoDomainPrefix=$PREFIX"

aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
  --query "Stacks[0].Outputs" --output table
POOL=$(aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
  --query "Stacks[0].Outputs[?OutputKey=='UserPoolId'].OutputValue" --output text)
CID=$(aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
  --query "Stacks[0].Outputs[?OutputKey=='ClientId'].OutputValue" --output text)
echo "Client secret: aws cognito-idp describe-user-pool-client --user-pool-id $POOL --client-id $CID --query UserPoolClient.ClientSecret --output text --region $REGION"
