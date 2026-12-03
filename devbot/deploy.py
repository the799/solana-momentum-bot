"""Deployment assistant: generates scripts and verification commands."""


def hardhat_config() -> str:
    return '''// hardhat.config.js
require("@nomicfoundation/hardhat-toolbox");
module.exports = {
  solidity: "0.8.20",
  networks: {
    sepolia: { url: process.env.RPC_URL, accounts: [process.env.PRIVATE_KEY] },
    mainnet: { url: process.env.RPC_URL, accounts: [process.env.PRIVATE_KEY] },
  },
  etherscan: { apiKey: process.env.ETHERSCAN_API_KEY },
};
'''


def deploy_script(contract_name="Memecoin", constructor_args=""):
    return f'''// scripts/deploy.js
const hre = require("hardhat");
async function main() {{
  const Factory = await hre.ethers.getContractFactory("{contract_name}");
  const contract = await Factory.deploy({constructor_args});
  await contract.waitForDeployment();
  console.log("Deployed to:", await contract.getAddress());
  console.log("Verify with: npx hardhat verify --network sepolia", await contract.getAddress(), {constructor_args or '""'});
}}
main().catch((e) => {{ console.error(e); process.exit(1); }});
'''


def foundry_commands(contract="src/Token.sol", name="Token") -> str:
    return (
        "forge build\n"
        "forge test -vv\n"
        f"forge create {contract} --rpc-url $RPC_URL --private-key $PRIVATE_KEY\n"
        f"forge verify-contract <ADDR> {name} --chain sepolia --etherscan-api-key $ETHERSCAN_API_KEY\n"
    )


def anchor_commands() -> str:
    return (
        "anchor build\n"
        "anchor test\n"
        "anchor deploy --provider.cluster devnet\n"
        "# verify on Solscan: https://solscan.io/token/<MINT>?cluster=devnet\n"
    )


def verification_commands(address, chain="ethereum") -> str:
    if chain == "solana":
        return f"solscan: https://solscan.io/token/{address}\nexplorer: https://explorer.solana.com/address/{address}"
    return (
        f"etherscan: https://etherscan.io/address/{address}\n"
        f"verify: npx hardhat verify --network mainnet {address}\n"
    )


def deploy_report() -> str:
    lines = ["=== Deployment Assistant ===", "\nHardhat config:", hardhat_config(),
             "\nDeploy script:", deploy_script(),
             "\nFoundry:", foundry_commands(),
             "\nAnchor:", anchor_commands(),
             "\nVerification:", verification_commands("0x...")]
    return "\n".join(lines)