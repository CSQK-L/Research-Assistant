"use client";

import { BRAND } from "@/app/common/brand";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader } from "@/components/ui/card";
import { KhojLogo } from "../logo/khojLogo";
import { Drawer, DrawerContent, DrawerTitle } from "@/components/ui/drawer";

export interface LoginPopupProps {
    isMobileWidth?: boolean;
    setShowLoginPrompt: (show: boolean) => void;
}

export default function LoginPopup(props: LoginPopupProps) {
    if (props.isMobileWidth) {
        return (
            <Drawer open={true} onClose={() => props.setShowLoginPrompt(false)}>
                <DrawerContent className="max-h-[92dvh] overflow-y-auto">
                    <DrawerTitle className="sr-only">Welcome to {BRAND.name}</DrawerTitle>
                    <PopUpContent {...props} />
                </DrawerContent>
            </Drawer>
        );
    }

    return (
        <div className="fixed inset-x-0 bottom-8 z-30 flex items-center justify-center">
            <PopUpContent {...props} />
        </div>
    );
}

function PopUpContent(props: LoginPopupProps) {
    return (
        <Card className="rounded-xl bg-card p-5 flex flex-col items-center justify-between gap-5 md:w-fit md:flex-row md:z-30 md:shadow-lg">
            {!props.isMobileWidth && <KhojLogo className="w-12 h-auto" />}
            <div className="flex flex-col items-start justify-center gap-2">
                <CardHeader className="p-0 text-xl font-bold">Welcome to {BRAND.name}</CardHeader>
                <CardDescription>Sign in to open your research workspace.</CardDescription>
            </div>
            <Button
                variant={"default"}
                className="px-5 py-3"
                onClick={() => props.setShowLoginPrompt(true)}
            >
                Sign in
            </Button>
        </Card>
    );
}
