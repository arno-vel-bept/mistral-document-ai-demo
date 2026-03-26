# API Params
AZURE_MISTRAL_ENDPOINT="https://guillaume-resource.services.ai.azure.com/providers/mistral/azure/ocr"
AZURE_FOUNDRY_KEY=$AZURE_FOUNDRY_KEY

# Read the pdf file
input_file_path="$HOME/Downloads/Offres-demploi-completes.pdf"
base64_value=$(cat "$input_file_path" | base64)
input_base64_value="data:application/pdf;base64,${base64_value}"

# read schema
schema=$(cat ./schema-with-arrays.json)

# Prepare JSON data
payload_body=$(cat <<EOF
{
    "model": "mistral-document-ai-2505",
    "document": {
        "type": "document_url",
        "document_url": "$input_base64_value"
    },
    "include_image_base64": true,
    "document_annotation_format": $schema
}
EOF
)

echo "$payload_body" | curl ${AZURE_MISTRAL_ENDPOINT} \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${AZURE_FOUNDRY_KEY}" \
  -d @- -o ocr_pdf_output.json
